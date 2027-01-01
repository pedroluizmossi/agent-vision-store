//! As regras do diagnóstico, sem tocar no sistema: o que conferir, onde procurar e o que cada achado quer dizer.
#![cfg_attr(not(windows), allow(dead_code))]

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use serde::Serialize;

pub struct Known {
    /// O comando, como se digita no terminal.
    pub id: &'static str,
    pub name: &'static str,
    pub group: &'static str,
    /// Como instalar. Vazio: não há um comando único.
    pub install: &'static str,
    /// Pastas em que o instalador o põe, para achar o que ficou fora do PATH.
    pub dirs: &'static [&'static str],
}

const fn known(id: &'static str, name: &'static str, group: &'static str, install: &'static str, dirs: &'static [&'static str]) -> Known {
    Known { id, name, group, install, dirs }
}

pub const TOOLS: &[Known] = &[
    known("claude", "Claude Code", "agents", "winget install --id Anthropic.ClaudeCode -e", &[r"%USERPROFILE%\.local\bin", r"%LOCALAPPDATA%\Microsoft\WinGet\Links"]),
    known("codex", "Codex", "agents", "winget install --id OpenAI.Codex -e", &[r"%LOCALAPPDATA%\Programs\OpenAI\Codex\bin", r"%LOCALAPPDATA%\Microsoft\WinGet\Links"]),
    known("omp", "Oh My Pi", "agents", "", &[r"%USERPROFILE%\.local\bin", r"%APPDATA%\npm"]),
    known("agy", "Antigravity", "agents", "", &[r"%USERPROFILE%\.local\bin"]),
    known("git", "Git", "base", "winget install --id Git.Git -e", &[r"%ProgramFiles%\Git\cmd", r"%LOCALAPPDATA%\Programs\Git\cmd"]),
    known("gh", "GitHub CLI", "base", "winget install --id GitHub.cli -e", &[r"%ProgramFiles%\GitHub CLI"]),
    known("pwsh", "PowerShell 7", "base", "winget install --id Microsoft.PowerShell -e", &[r"%ProgramFiles%\PowerShell\7"]),
    known("node", "Node.js", "languages", "winget install --id OpenJS.NodeJS.LTS -e", &[r"%ProgramFiles%\nodejs"]),
    known("npm", "npm", "languages", "winget install --id OpenJS.NodeJS.LTS -e", &[r"%ProgramFiles%\nodejs"]),
    known("pnpm", "pnpm", "languages", "winget install --id pnpm.pnpm -e", &[r"%APPDATA%\npm", r"%LOCALAPPDATA%\pnpm"]),
    known("python", "Python", "languages", "winget install --id Python.Python.3.13 -e", &[]),
    known("cargo", "Rust (cargo)", "languages", "winget install --id Rustlang.Rustup -e", &[r"%USERPROFILE%\.cargo\bin"]),
    known("dotnet", ".NET SDK", "languages", "winget install --id Microsoft.DotNet.SDK.10 -e", &[r"%ProgramFiles%\dotnet"]),
    known("docker", "Docker", "languages", "winget install --id Docker.DockerDesktop -e", &[r"%ProgramFiles%\Docker\Docker\resources\bin"]),
];

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum State {
    /// Os agents o acham.
    Ok,
    /// Está no PATH do Windows, mas o daemon abriu antes.
    Restart,
    /// Instalado numa pasta conhecida que não está no PATH.
    OutsidePath,
    /// Só o atalho que abre a Microsoft Store.
    Stub,
    Missing,
}

#[derive(Serialize)]
pub struct Tool {
    pub id: &'static str,
    pub name: &'static str,
    pub group: &'static str,
    pub state: State,
    pub path: Option<PathBuf>,
    pub version: Option<String>,
    #[serde(skip_serializing_if = "str::is_empty")]
    pub install: &'static str,
}

/// Uma configuração do Windows. O texto de cada uma fica na tela, pelo `id`.
#[derive(Serialize)]
pub struct Setting {
    pub id: &'static str,
    pub ok: bool,
    /// O que foi achado: a política em vigor, as pastas que não existem.
    pub detail: String,
    /// O comando que resolve, para a pessoa rodar.
    #[serde(skip_serializing_if = "str::is_empty")]
    pub fix: &'static str,
    /// O comando pede um terminal de administrador.
    pub admin: bool,
}

#[derive(Serialize)]
pub struct Report {
    pub windows: String,
    pub tools: Vec<Tool>,
    pub settings: Vec<Setting>,
}

/// As pastas de um PATH, com as variáveis (`%USERPROFILE%`) trocadas e sem repetir.
pub fn folders(path: &str, vars: &BTreeMap<String, String>) -> Vec<PathBuf> {
    let mut seen = Vec::<String>::new();
    path.split(';')
        .map(|part| expand(part.trim().trim_matches('"'), vars))
        .filter(|part| !part.is_empty())
        .filter(|part| {
            let key = part.trim_end_matches('\\').to_lowercase();
            let new = !seen.contains(&key);
            if new {
                seen.push(key);
            }
            new
        })
        .map(PathBuf::from)
        .collect()
}

/// Troca `%NOME%` pelo valor; a que não se conhece fica como está. `vars` tem os nomes em maiúsculas.
pub fn expand(text: &str, vars: &BTreeMap<String, String>) -> String {
    let mut out = String::new();
    let mut rest = text;
    while let Some(start) = rest.find('%') {
        out.push_str(&rest[..start]);
        let after = &rest[start + 1..];
        match after.find('%').map(|end| (&after[..end], &after[end + 1..])) {
            Some((name, next)) if vars.contains_key(&name.to_uppercase()) => {
                out.push_str(&vars[&name.to_uppercase()]);
                rest = next;
            }
            _ => {
                out.push('%');
                rest = after;
            }
        }
    }
    out + rest
}

/// O programa `name` na primeira pasta que o tem, na ordem de extensões do Windows.
pub fn find(name: &str, dirs: &[PathBuf]) -> Option<PathBuf> {
    dirs.iter().find_map(|dir| ["exe", "cmd", "bat"].iter().map(|ext| dir.join(format!("{name}.{ext}"))).find(|path| path.symlink_metadata().is_ok_and(|meta| !meta.is_dir())))
}

/// Um atalho de `WindowsApps`: pode ser um programa da Store de verdade ou só o convite para instalá-lo, que não diz a versão.
pub fn is_store_alias(path: &Path) -> bool {
    path.parent().is_some_and(|dir| dir.to_string_lossy().to_lowercase().ends_with(r"microsoft\windowsapps"))
}

/// O número da versão na primeira linha que tiver um: `git version 2.56.1.windows.2` vira `2.56.1.windows.2`.
pub fn version_in(output: &str) -> Option<String> {
    output.lines().find_map(|line| {
        line.split(|c: char| c.is_whitespace() || matches!(c, ',' | '(' | ')'))
            .map(|word| word.trim_start_matches(['v', 'V']))
            .find(|word| word.starts_with(|c: char| c.is_ascii_digit()) && word.contains('.'))
            .map(|word| word.chars().take(40).collect())
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn vars() -> BTreeMap<String, String> {
        BTreeMap::from([("USERPROFILE".into(), r"C:\Users\ana".into())])
    }

    #[test]
    fn o_path_sai_sem_variavel_sem_aspas_e_sem_repetir() {
        let found = folders(r#"C:\A;"C:\B c";;%UserProfile%\bin;c:\a\;%NADA%\x"#, &vars());
        assert_eq!(found, [r"C:\A", r"C:\B c", r"C:\Users\ana\bin", r"%NADA%\x"].map(PathBuf::from));
        assert_eq!(expand("100%", &vars()), "100%");
    }

    #[test]
    fn a_versao_sai_do_que_cada_programa_diz() {
        for (said, version) in [
            ("git version 2.56.1.windows.2", "2.56.1.windows.2"),
            ("v24.1.0\n", "24.1.0"),
            ("2.1.358 (Claude Code)", "2.1.358"),
            ("Docker version 29.0.1, build abc", "29.0.1"),
            ("aviso qualquer\ncodex-cli 0.180.0", "0.180.0"),
        ] {
            assert_eq!(version_in(said).as_deref(), Some(version));
        }
        assert_eq!(version_in("Python"), None);
    }

    #[test]
    fn acha_o_exe_antes_do_cmd_e_a_primeira_pasta_ganha() {
        let base = std::env::temp_dir().join(format!("av-environment-{}", std::process::id()));
        let (a, b) = (base.join("a"), base.join("b"));
        for dir in [&a, &b] {
            std::fs::create_dir_all(dir).unwrap();
        }
        for file in [a.join("npm.cmd"), b.join("npm.exe"), a.join("git.cmd"), a.join("git.exe")] {
            std::fs::write(file, "").unwrap();
        }
        let dirs = [a.clone(), b];
        assert_eq!(find("npm", &dirs), Some(a.join("npm.cmd")));
        assert_eq!(find("git", &dirs), Some(a.join("git.exe")));
        assert_eq!(find("node", &dirs), None);
        std::fs::remove_dir_all(base).unwrap();
    }

    #[test]
    fn cada_ferramenta_tem_um_nome_so() {
        let mut ids: Vec<_> = TOOLS.iter().map(|tool| tool.id).collect();
        ids.sort_unstable();
        ids.dedup();
        assert_eq!(ids.len(), TOOLS.len());
    }
}
