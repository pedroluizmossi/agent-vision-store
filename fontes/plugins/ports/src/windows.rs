//! As chamadas do Windows: a tabela de conexões, os processos e o encerramento.
use std::collections::HashMap;
use std::ffi::c_void;

use windows_sys::Win32::Foundation::{CloseHandle, FILETIME, HANDLE, INVALID_HANDLE_VALUE, WAIT_OBJECT_0};
use windows_sys::Win32::NetworkManagement::IpHelper::{
    GetExtendedTcpTable, MIB_TCP6ROW_OWNER_PID, MIB_TCPROW_OWNER_PID, TCP_TABLE_OWNER_PID_LISTENER,
};
use windows_sys::Win32::System::Diagnostics::ToolHelp::{CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS};
use windows_sys::Win32::System::Threading::{
    GetProcessTimes, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_SYNCHRONIZE, PROCESS_TERMINATE, QueryFullProcessImageNameW, TerminateProcess,
    WaitForSingleObject,
};

use crate::listing::{Entry, kind, merge};

const AF_INET: u32 = 2;
const AF_INET6: u32 = 23;
/// De 1601, o começo do `FILETIME`, até 1970, em milissegundos.
const EPOCH: u64 = 11_644_473_600_000;
/// `ProcessCommandLineInformation`.
const COMMAND_LINE: i32 = 60;
const MAX_COMMAND: usize = 400;

#[link(name = "ntdll")]
unsafe extern "system" {
    fn NtQueryInformationProcess(process: HANDLE, class: i32, info: *mut c_void, length: u32, returned: *mut u32) -> i32;
}

/// Um handle que se fecha sozinho.
struct Handle(HANDLE);

impl Drop for Handle {
    fn drop(&mut self) {
        // SAFETY: só se constrói com um handle aberto por este módulo.
        unsafe { CloseHandle(self.0) };
    }
}

fn open(pid: u32, access: u32) -> Option<Handle> {
    // SAFETY: a chamada só lê os números; o nulo vira `None`.
    let handle = unsafe { OpenProcess(access, 0, pid) };
    (!handle.is_null()).then_some(Handle(handle))
}

/// As linhas de uma tabela do `GetExtendedTcpTable`: a contagem e, logo depois, as linhas.
fn table<Row: Copy>(family: u32) -> Result<Vec<Row>, String> {
    let mut size = 0u32;
    for _ in 0..5 {
        // `u32`: o alinhamento das linhas, que só têm campos de até 4 bytes.
        let mut buffer = vec![0u32; (size as usize).div_ceil(4) + 1];
        let mut room = (buffer.len() * 4) as u32;
        // SAFETY: `room` é o tamanho de `buffer` em bytes.
        let code = unsafe { GetExtendedTcpTable(buffer.as_mut_ptr().cast(), &mut room, 0, family, TCP_TABLE_OWNER_PID_LISTENER, 0) };
        if code == 0 {
            let fits = (buffer.len() * 4 - 4) / size_of::<Row>();
            let count = (buffer[0] as usize).min(fits);
            // SAFETY: as linhas vêm depois da contagem, e `count` não passa do que cabe no buffer.
            return Ok((0..count).map(|at| unsafe { buffer.as_ptr().add(1).cast::<Row>().add(at).read_unaligned() }).collect());
        }
        // 122: o buffer é pequeno. A tabela pode crescer entre duas chamadas, daí a folga.
        if code != 122 {
            return Err(format!("O Windows não deu a lista de portas (erro {code})."));
        }
        size = room + 1024;
    }
    Err("A lista de portas mudou demais durante a leitura. Tente de novo.".into())
}

/// A porta vem em ordem de rede nos 16 bits de baixo.
fn port(raw: u32) -> u16 {
    u16::from_be(raw as u16)
}

/// O nome e o pai de cada processo, também dos que não se pode abrir.
fn processes() -> HashMap<u32, (String, u32)> {
    let mut found = HashMap::new();
    // SAFETY: `entry` tem o tamanho declarado, e o handle é conferido antes do uso.
    unsafe {
        let snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if snapshot == INVALID_HANDLE_VALUE {
            return found;
        }
        let snapshot = Handle(snapshot);
        let mut entry: PROCESSENTRY32W = std::mem::zeroed();
        entry.dwSize = size_of::<PROCESSENTRY32W>() as u32;
        let mut more = Process32FirstW(snapshot.0, &mut entry);
        while more != 0 {
            let end = entry.szExeFile.iter().position(|c| *c == 0).unwrap_or(entry.szExeFile.len());
            found.insert(entry.th32ProcessID, (String::from_utf16_lossy(&entry.szExeFile[..end]), entry.th32ParentProcessID));
            more = Process32NextW(snapshot.0, &mut entry);
        }
    }
    found
}

fn path(process: &Handle) -> Option<String> {
    let mut buffer = vec![0u16; 32768];
    let mut length = buffer.len() as u32;
    // SAFETY: `length` é o tamanho de `buffer`, e volta com o que foi escrito.
    let done = unsafe { QueryFullProcessImageNameW(process.0, 0, buffer.as_mut_ptr(), &mut length) };
    (done != 0).then(|| String::from_utf16_lossy(&buffer[..length as usize]))
}

fn started(process: &Handle) -> u64 {
    let mut times = [FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 }; 4];
    let [created, exited, kernel, user] = &mut times;
    // SAFETY: quatro `FILETIME` válidos.
    if unsafe { GetProcessTimes(process.0, created, exited, kernel, user) } == 0 {
        return 0;
    }
    let ticks = (u64::from(created.dwHighDateTime) << 32) | u64::from(created.dwLowDateTime);
    (ticks / 10_000).saturating_sub(EPOCH)
}

/// A linha de comando: um `UNICODE_STRING` (tamanho em bytes, capacidade e ponteiro) seguido do texto.
fn command(process: &Handle) -> Option<String> {
    // `u64`: o alinhamento do ponteiro.
    let mut buffer = vec![0u64; 8192 + 2];
    let bytes = (buffer.len() * 8) as u32;
    let mut returned = 0;
    // SAFETY: `bytes` é o tamanho de `buffer`.
    if unsafe { NtQueryInformationProcess(process.0, COMMAND_LINE, buffer.as_mut_ptr().cast(), bytes, &mut returned) } < 0 {
        return None;
    }
    let length = (buffer[0] as u16) as usize / 2;
    let fits = (buffer.len() * 8 - 16) / 2;
    // SAFETY: o texto fica logo depois do cabeçalho de 16 bytes, e `length` não passa do buffer.
    let text = unsafe { std::slice::from_raw_parts(buffer.as_ptr().add(2).cast::<u16>(), length.min(fits)) };
    let text = String::from_utf16_lossy(text);
    let text = text.trim();
    (!text.is_empty()).then(|| if text.chars().count() > MAX_COMMAND { text.chars().take(MAX_COMMAND).chain(['…']).collect() } else { text.to_owned() })
}

pub fn list() -> Result<Vec<Entry>, String> {
    let mut sockets: Vec<(u16, u32, bool)> = table::<MIB_TCPROW_OWNER_PID>(AF_INET)?
        .iter()
        // `127.x.x.x`, em ordem de rede: o primeiro número é o byte de baixo.
        .map(|row| (port(row.dwLocalPort), row.dwOwningPid, row.dwLocalAddr as u8 != 127))
        .collect();
    let loopback = std::net::Ipv6Addr::LOCALHOST.octets();
    sockets.extend(table::<MIB_TCP6ROW_OWNER_PID>(AF_INET6)?.iter().map(|row| (port(row.dwLocalPort), row.dwOwningPid, row.ucLocalAddr != loopback)));

    let all = processes();
    // Quem abriu este plugin: o daemon e, acima dele, o app.
    let mut ours = Vec::new();
    let mut at = std::process::id();
    while let Some((name, parent)) = all.get(&at) {
        if !matches!(name.to_lowercase().as_str(), "agent-vision-app.exe" | "av.exe") && at != std::process::id() {
            break;
        }
        ours.push(at);
        at = *parent;
        if ours.contains(&at) {
            break;
        }
    }
    let windows_dir = std::env::var("SystemRoot").unwrap_or_else(|_| r"C:\Windows".into());
    let mut known = HashMap::new();
    let found = sockets.into_iter().map(|(port, pid, exposed)| {
        let (name, path, command, started, kind) = known
            .entry(pid)
            .or_insert_with(|| {
                let process = open(pid, PROCESS_QUERY_LIMITED_INFORMATION);
                let path = process.as_ref().and_then(path);
                let name = all.get(&pid).map_or_else(|| "?".to_owned(), |(name, _)| name.clone());
                let may = open(pid, PROCESS_TERMINATE).is_some();
                let kind = kind(&name, path.as_deref(), &windows_dir, may, ours.contains(&pid));
                (name, path, process.as_ref().and_then(command), process.as_ref().map_or(0, started), kind)
            })
            .clone();
        Entry { port, pid, name, kind, exposed, path, command, started }
    });
    Ok(merge(found.collect()))
}

/// Encerra o processo e espera ele sair. Quem chama já conferiu com [`crate::listing::may_stop`].
pub fn stop(pid: u32) -> Result<(), String> {
    let process = open(pid, PROCESS_TERMINATE | PROCESS_SYNCHRONIZE).ok_or("O Windows não deixou encerrar este programa.")?;
    // SAFETY: o handle está aberto com as permissões que as duas chamadas pedem.
    unsafe {
        if TerminateProcess(process.0, 1) == 0 {
            return Err("O Windows não deixou encerrar este programa.".into());
        }
        if WaitForSingleObject(process.0, 5000) != WAIT_OBJECT_0 {
            return Err("O programa ainda não saiu. Confira a lista em alguns segundos.".into());
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;
    use std::process::Command;

    #[test]
    fn acha_a_porta_que_este_teste_abriu() {
        let (local, open) = (TcpListener::bind("127.0.0.1:0").unwrap(), TcpListener::bind("[::1]:0").unwrap());
        let found = list().unwrap();
        for listener in [&local, &open] {
            let port = listener.local_addr().unwrap().port();
            let entry = found.iter().find(|entry| entry.port == port).unwrap();
            assert_eq!((entry.pid, entry.exposed), (std::process::id(), false));
            assert!(entry.path.is_some() && entry.command.is_some() && entry.started > 1_700_000_000_000);
        }
    }

    #[test]
    fn encerra_so_o_processo_pedido() {
        let mut child = Command::new("ping").args(["-n", "60", "127.0.0.1"]).stdout(std::process::Stdio::null()).spawn().unwrap();
        stop(child.id()).unwrap();
        assert!(child.try_wait().unwrap().is_some());
        assert!(stop(4).is_err(), "o processo do sistema não abre");
    }
}
