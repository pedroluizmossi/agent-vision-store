//! O plugin Portas: quem ocupa cada porta deste Windows, e encerrar um programa a pedido da pessoa.
//!
//! - **Só a tela encerra.** A ferramenta `stop` não chega aos agents (`visibility: ["app"]`), e a tela pergunta antes.
//! - **Encerrar confere de novo**: o programa ainda escuta naquela porta e começou na mesma hora. O Windows reaproveita o número de um processo.
//! - **Nunca se encerra** um programa do Windows, um que o usuário não pode abrir ou o próprio agent-vision ([`Kind`]).
//! - A linha de comando pode levar uma senha: ela só vai para a tela, nunca para um agent.
//! - **A saída padrão é do protocolo.** Nada de `println!`.
mod listing;
#[cfg(windows)]
mod windows;

use av_plugin_sdk::{Context, Error, Init, Plugin, ToolResult};
use listing::Entry;
use serde_json::{Map, Value, json};

const UI_URI: &str = "ui://ports/ports.html";

#[cfg(not(windows))]
mod windows {
    use super::Entry;
    const ONLY: &str = "Este plugin só funciona no Windows.";
    pub fn list() -> Result<Vec<Entry>, String> {
        Err(ONLY.into())
    }
    pub fn stop(_: u32) -> Result<(), String> {
        Err(ONLY.into())
    }
}

fn catalog() -> Value {
    json!([
        {
            "name": "list_ports",
            "description": "Lista as portas TCP em uso neste Windows e o programa que ocupa cada uma. Use quando um servidor disser que a porta já está em uso. Só consulta: encerrar um programa é com o usuário, pela tela Portas.",
            "inputSchema": { "type": "object", "properties": { "port": { "type": "integer", "minimum": 1, "maximum": 65535, "description": "Só esta porta." } } },
            "annotations": { "readOnlyHint": true },
        },
        {
            "name": "state", "description": "As portas para a tela.", "inputSchema": { "type": "object", "properties": {} },
            "annotations": { "readOnlyHint": true },
            "_meta": { "ui": { "resourceUri": UI_URI, "visibility": ["app"] } },
        },
        {
            "name": "stop", "description": "Encerra o programa de uma porta.",
            "inputSchema": {
                "type": "object", "required": ["pid", "started", "port"],
                "properties": { "pid": { "type": "integer" }, "started": { "type": "integer" }, "port": { "type": "integer" } },
            },
            "annotations": { "readOnlyHint": false, "destructiveHint": true },
            "_meta": { "ui": { "resourceUri": UI_URI, "visibility": ["app"] } },
        },
    ])
}

fn run(name: &str, args: &Value) -> Result<Value, String> {
    let number = |key: &str| args[key].as_u64().ok_or_else(|| format!("`{key}` inválido"));
    match name {
        "list_ports" => {
            let port = args["port"].as_u64();
            let found: Vec<Value> = windows::list()?.iter().filter(|entry| port.is_none_or(|port| port == u64::from(entry.port))).map(Entry::for_agents).collect();
            Ok(json!({ "ports": found }))
        }
        "state" => Ok(json!({ "ports": windows::list()? })),
        "stop" => {
            let (pid, started, port) = (number("pid")?, number("started")?, number("port")?);
            listing::may_stop(&windows::list()?, pid, started, port)?;
            windows::stop(pid as u32)?;
            Ok(json!({ "stopped": true }))
        }
        _ => Err("Ferramenta desconhecida.".into()),
    }
}

struct Ports;

impl Plugin for Ports {
    fn initialize(&self, _: &Context, _: Init) -> Result<Map<String, Value>, Error> {
        Ok(Map::from_iter([("name".to_owned(), json!("Portas"))]))
    }

    fn extension(&self, _: &Context, method: &str, params: &Value) -> Option<Result<Value, Error>> {
        Some(match method {
            "tools/list" => Ok(json!({ "tools": catalog() })),
            "ui/render" if params["id"] == "ports" => {
                Ok(json!({ "text": "", "blocks": [{ "type": "mcp_app", "uri": UI_URI, "title": "Portas", "full_bleed": true }] }))
            }
            "ui/render" | "ui/action" => Err(Error::invalid_params("Ação desconhecida.")),
            "resources/read" if params["uri"] == UI_URI => {
                Ok(json!({ "contents": [{ "uri": UI_URI, "mimeType": "text/html;profile=mcp-app", "file": "ui/ports.html" }] }))
            }
            _ => return None,
        })
    }

    fn call_tool(&self, ctx: &Context, name: &str, args: Value) -> Result<ToolResult, Error> {
        let reply = run(name, &args);
        if name == "stop" && reply.is_ok() {
            ctx.info(format!("processo {} da porta {} encerrado a pedido do usuário", args["pid"], args["port"]));
        }
        Ok(reply.map_or_else(ToolResult::error, |value| ToolResult::text(value.to_string())))
    }
}

fn main() -> std::io::Result<()> {
    av_plugin_sdk::run(Ports)
}
