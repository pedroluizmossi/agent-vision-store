//! O que se diz de cada porta e quando dá para encerrar o programa dela, sem tocar no sistema.
#![cfg_attr(not(windows), allow(dead_code))]

use serde::Serialize;
use serde_json::{Value, json};

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    /// Um servidor de desenvolvimento, pelo nome do programa.
    Dev,
    /// Outro programa do usuário.
    App,
    /// O próprio agent-vision.
    AgentVision,
    /// Do Windows, ou que o usuário não pode abrir.
    System,
}

#[derive(Debug, Clone, Serialize)]
pub struct Entry {
    pub port: u16,
    pub pid: u32,
    pub name: String,
    pub kind: Kind,
    /// Aceita conexões de outros computadores, e não só deste.
    pub exposed: bool,
    pub path: Option<String>,
    pub command: Option<String>,
    /// Quando começou, em milissegundos desde 1970; `0` se não dá para saber.
    pub started: u64,
}

impl Entry {
    /// Sem a linha de comando, que pode levar uma senha.
    pub fn for_agents(&self) -> Value {
        json!({ "port": self.port, "pid": self.pid, "program": self.name, "path": self.path, "kind": self.kind, "exposed": self.exposed })
    }
}

const DEV: &[&str] = &[
    "node", "bun", "deno", "python", "pythonw", "py", "java", "javaw", "dotnet", "iisexpress", "php", "ruby", "go", "cargo", "uvicorn", "nginx", "httpd", "caddy",
    "postgres", "mysqld", "mariadbd", "mongod", "redis-server", "com.docker.backend", "wslrelay", "ollama",
];

/// `opened`: o usuário pode abrir o processo. `ours`: o daemon que abriu este plugin, ou o app acima dele.
pub fn kind(name: &str, path: Option<&str>, windows_dir: &str, opened: bool, ours: bool) -> Kind {
    let name = name.to_lowercase();
    let stem = name.strip_suffix(".exe").unwrap_or(&name);
    if ours || matches!(stem, "agent-vision-app" | "av") {
        return Kind::AgentVision;
    }
    let inside = |path: &str| path.to_lowercase().starts_with(&format!("{}\\", windows_dir.trim_end_matches('\\').to_lowercase()));
    if !opened || path.is_none_or(inside) {
        return Kind::System;
    }
    if DEV.contains(&stem) { Kind::Dev } else { Kind::App }
}

/// O mesmo programa na mesma porta pode aparecer no IPv4 e no IPv6: vira um só, aberto para fora se um dos dois for.
pub fn merge(mut found: Vec<Entry>) -> Vec<Entry> {
    found.sort_by_key(|entry| (entry.port, entry.pid));
    found.dedup_by(|next, kept| {
        let same = (next.port, next.pid) == (kept.port, kept.pid);
        if same {
            kept.exposed |= next.exposed;
        }
        same
    });
    found
}

/// O programa que a pessoa viu na tela ainda é o que está na porta, e pode ser encerrado.
pub fn may_stop(now: &[Entry], pid: u64, started: u64, port: u64) -> Result<(), String> {
    let entry = now
        .iter()
        .find(|entry| u64::from(entry.pid) == pid && u64::from(entry.port) == port && entry.started == started && started != 0)
        .ok_or("A porta mudou de dono desde a última leitura. Confira a lista de novo.")?;
    match entry.kind {
        Kind::Dev | Kind::App => Ok(()),
        Kind::AgentVision => Err("Este é o próprio agent-vision.".into()),
        Kind::System => Err("Este programa é do Windows ou de outro usuário.".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn entry(port: u16, pid: u32, kind: Kind) -> Entry {
        Entry { port, pid, name: "node.exe".into(), kind, exposed: false, path: None, command: Some("node --token=segredo".into()), started: 7 }
    }

    #[test]
    fn so_encerra_o_mesmo_programa_na_mesma_porta() {
        let now = [entry(3000, 10, Kind::Dev), entry(7317, 11, Kind::AgentVision), entry(135, 12, Kind::System)];
        assert!(may_stop(&now, 10, 7, 3000).is_ok());
        for (pid, started, port) in [(10, 8, 3000), (10, 7, 3001), (99, 7, 3000), (11, 7, 7317), (12, 7, 135)] {
            assert!(may_stop(&now, pid, started, port).is_err(), "{pid} {started} {port}");
        }
        // Sem saber quando começou, não dá para garantir que é o mesmo.
        let mut unknown = entry(3000, 10, Kind::Dev);
        unknown.started = 0;
        assert!(may_stop(&[unknown], 10, 0, 3000).is_err());
    }

    #[test]
    fn o_tipo_protege_o_windows_e_o_agent_vision() {
        let of = |name, path, opened, ours| kind(name, path, r"C:\Windows", opened, ours);
        assert_eq!(of("node.exe", Some(r"C:\Program Files\nodejs\node.exe"), true, false), Kind::Dev);
        assert_eq!(of("Spotify.exe", Some(r"C:\Users\ana\Spotify.exe"), true, false), Kind::App);
        assert_eq!(of("svchost.exe", Some(r"c:\windows\System32\svchost.exe"), true, false), Kind::System);
        assert_eq!(of("node.exe", Some(r"C:\WindowsApps\node.exe"), true, false), Kind::Dev, "outra pasta que só começa igual");
        assert_eq!(of("servico.exe", None, false, false), Kind::System);
        assert_eq!(of("av.exe", Some(r"C:\x\av.exe"), true, false), Kind::AgentVision);
        assert_eq!(of("outro.exe", Some(r"C:\x\outro.exe"), true, true), Kind::AgentVision);
    }

    #[test]
    fn ipv4_e_ipv6_viram_um_e_o_agent_nao_ve_a_linha_de_comando() {
        let mut open = entry(3000, 10, Kind::Dev);
        open.exposed = true;
        let found = merge(vec![entry(8080, 11, Kind::Dev), entry(3000, 10, Kind::Dev), open]);
        assert_eq!(found.iter().map(|e| (e.port, e.exposed)).collect::<Vec<_>>(), [(3000, true), (8080, false)]);
        assert!(!found[0].for_agents().to_string().contains("segredo"));
    }
}
