//! O que se lê do Windows: o registro, o disco e a versão de cada programa.
//!
//! O daemon abre o plugin com `USERPROFILE` e as pastas temporárias trocadas pela `data/`. As pastas de verdade vêm do registro, e são elas que os
//! programas recebem ao dizer a versão: sem isso, uma CLI criaria a configuração dela dentro do plugin.
use std::collections::BTreeMap;
use std::io::Read;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use winreg::RegKey;
use winreg::enums::{HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE};

use crate::diagnosis::{Known, Report, Setting, State, TOOLS, Tool, expand, find, folders, is_store_alias, version_in};

const VERSION_WAIT: Duration = Duration::from_secs(6);
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

fn text(root: &RegKey, key: &str, name: &str) -> Option<String> {
    root.open_subkey(key).ok()?.get_value(name).ok()
}

fn number(root: &RegKey, key: &str, name: &str) -> Option<u32> {
    root.open_subkey(key).ok()?.get_value(name).ok()
}

/// As variáveis que aparecem num PATH, com os valores do usuário de verdade.
fn variables(user: &RegKey, machine: &RegKey) -> BTreeMap<String, String> {
    let mut vars = BTreeMap::new();
    for name in ["USERPROFILE", "LOCALAPPDATA", "APPDATA"] {
        if let Some(value) = text(user, "Volatile Environment", name) {
            vars.insert(name.to_owned(), value);
        }
    }
    for name in ["SystemRoot", "WINDIR"] {
        if let Ok(value) = std::env::var(name) {
            vars.insert(name.to_uppercase(), value);
        }
    }
    let current = r"SOFTWARE\Microsoft\Windows\CurrentVersion";
    for (name, value) in [("PROGRAMFILES", "ProgramFilesDir"), ("PROGRAMFILES(X86)", "ProgramFilesDir (x86)")] {
        if let Some(value) = text(machine, current, value) {
            vars.insert(name.to_owned(), value);
        }
    }
    vars
}

/// A saída de `<programa> --version`; `None` se ele falhou ou passou do prazo. `vars` leva o PATH de agora: o `pnpm.cmd` precisa achar o `node`.
fn version(program: &Path, vars: &BTreeMap<String, String>) -> Option<String> {
    let mut child = Command::new(program)
        .arg("--version")
        .envs(vars)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
        .ok()?;
    let limit = Instant::now() + VERSION_WAIT;
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) if Instant::now() < limit => std::thread::sleep(Duration::from_millis(25)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    };
    let mut said = Vec::new();
    child.stdout.take()?.take(4096).read_to_end(&mut said).ok()?;
    status.success().then(|| version_in(&String::from_utf8_lossy(&said))).flatten()
}

struct Paths {
    /// O PATH que o daemon deu a este processo.
    now: Vec<PathBuf>,
    /// O PATH de um programa aberto agora.
    next: Vec<PathBuf>,
}

fn tool(known: &'static Known, paths: &Paths, vars: &BTreeMap<String, String>) -> Tool {
    let usual: Vec<PathBuf> = known.dirs.iter().map(|dir| PathBuf::from(expand(dir, vars))).collect();
    let mut stub = None;
    let found = [(State::Ok, &paths.now), (State::Restart, &paths.next), (State::OutsidePath, &usual)].into_iter().find_map(|(state, dirs)| {
        let path = find(known.id, dirs)?;
        let version = version(&path, vars);
        if version.is_none() && is_store_alias(&path) {
            stub = Some(path);
            return None;
        }
        Some((state, path, version))
    });
    let (state, path, version) = match found {
        Some((state, path, version)) => (state, Some(path), version),
        None => (if stub.is_some() { State::Stub } else { State::Missing }, stub, None),
    };
    Tool { id: known.id, name: known.name, group: known.group, state, path, version, install: known.install }
}

/// A política que vale para o Windows PowerShell, na ordem dele. Sem nenhuma, um Windows de mesa usa `Restricted`.
fn execution_policy(user: &RegKey, machine: &RegKey) -> String {
    let (group, shell) = (r"SOFTWARE\Policies\Microsoft\Windows\PowerShell", r"SOFTWARE\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell");
    [(machine, group), (user, group), (user, shell), (machine, shell)]
        .into_iter()
        .filter_map(|(root, key)| text(root, key, "ExecutionPolicy"))
        .find(|policy| !policy.eq_ignore_ascii_case("undefined"))
        .unwrap_or_else(|| "Restricted".into())
}

fn settings(user: &RegKey, machine: &RegKey, paths: &Paths, vars: &BTreeMap<String, String>) -> Vec<Setting> {
    let long = number(machine, r"SYSTEM\CurrentControlSet\Control\FileSystem", "LongPathsEnabled") == Some(1);
    let policy = execution_policy(user, machine);
    let blocked = ["restricted", "allsigned"].contains(&policy.to_lowercase().as_str());
    let links = number(machine, r"SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock", "AllowDevelopmentWithoutDevLicense") == Some(1);
    let gone: Vec<String> = paths.next.iter().filter(|dir| !dir.is_dir()).map(|dir| dir.display().to_string()).collect();
    let python3 = find("python3", &paths.next).filter(|path| is_store_alias(path) && version(path, vars).is_none());
    vec![
        Setting {
            id: "execution_policy",
            ok: !blocked,
            detail: policy,
            fix: "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned",
            admin: false,
        },
        Setting {
            id: "long_paths",
            ok: long,
            detail: String::new(),
            fix: r"New-ItemProperty -Path HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem -Name LongPathsEnabled -Value 1 -PropertyType DWord -Force",
            admin: true,
        },
        Setting { id: "developer_mode", ok: links, detail: String::new(), fix: "start ms-settings:developers", admin: false },
        Setting {
            id: "python3_alias",
            ok: python3.is_none(),
            detail: python3.map(|path| path.display().to_string()).unwrap_or_default(),
            fix: "start ms-settings:advanced-apps",
            admin: false,
        },
        Setting { id: "dead_folders", ok: gone.is_empty(), detail: gone.join("\n"), fix: "", admin: false },
    ]
}

pub fn check() -> Report {
    let (user, machine) = (RegKey::predef(HKEY_CURRENT_USER), RegKey::predef(HKEY_LOCAL_MACHINE));
    let mut vars = variables(&user, &machine);
    let registry = [
        text(&machine, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment", "Path"),
        text(&user, "Environment", "Path"),
    ];
    let paths = Paths {
        now: folders(&std::env::var("PATH").unwrap_or_default(), &vars),
        next: folders(&registry.into_iter().flatten().collect::<Vec<_>>().join(";"), &vars),
    };
    if let Ok(path) = std::env::join_paths(paths.next.iter().chain(&paths.now)) {
        vars.insert("PATH".to_owned(), path.to_string_lossy().into_owned());
    }
    std::thread::scope(|scope| {
        let (paths, vars) = (&paths, &vars);
        let waiting: Vec<_> = TOOLS.iter().map(|known| scope.spawn(move || tool(known, paths, vars))).collect();
        let settings = settings(&user, &machine, paths, vars);
        let current = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion";
        let build = text(&machine, current, "CurrentBuild").unwrap_or_default();
        // O registro ainda diz "Windows 10" no 11: quem os separa é o número da compilação.
        let name = if build.parse::<u32>().is_ok_and(|build| build >= 22000) { "Windows 11" } else { "Windows 10" };
        Report { windows: format!("{name} ({build})"), tools: waiting.into_iter().filter_map(|worker| worker.join().ok()).collect(), settings }
    })
}
