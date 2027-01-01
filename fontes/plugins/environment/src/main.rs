//! O plugin Ambiente: o que os agents enxergam neste Windows, e o que falta ou atrapalha. Só lê.
//!
//! - **O PATH deste processo é o do daemon**, o mesmo que os agents recebem. O do registro é o de um programa aberto agora: o que está só nele
//!   foi instalado depois que o daemon abriu.
//! - **Nada é instalado nem mudado.** A tela mostra o comando, e quem o roda é a pessoa.
//! - Cada programa achado roda uma vez com `--version`, com prazo ([`VERSION_WAIT`]).
//! - **A saída padrão é do protocolo.** Nada de `println!`.
mod diagnosis;
#[cfg(windows)]
mod windows;

use av_plugin_sdk::{Context, Error, Init, Plugin, ToolResult};
use serde_json::{Map, Value, json};

const UI_URI: &str = "ui://environment/environment.html";

#[cfg(windows)]
fn check() -> Result<Value, String> {
    serde_json::to_value(windows::check()).map_err(|e| e.to_string())
}

#[cfg(not(windows))]
fn check() -> Result<Value, String> {
    Err("Este plugin só funciona no Windows.".into())
}

fn catalog() -> Value {
    let empty = json!({ "type": "object", "properties": {} });
    json!([
        {
            "name": "check_environment",
            "description": "Diz quais ferramentas de desenvolvimento os agents enxergam neste Windows, com a versão, quais estão instaladas mas fora do PATH e quais faltam, e as configurações do sistema que costumam atrapalhar. Use quando um comando não for encontrado, antes de sugerir uma instalação. Só consulta.",
            "inputSchema": empty,
            "annotations": { "readOnlyHint": true },
        },
        {
            "name": "state", "description": "O diagnóstico para a tela.", "inputSchema": empty,
            "annotations": { "readOnlyHint": true },
            "_meta": { "ui": { "resourceUri": UI_URI, "visibility": ["app"] } },
        },
    ])
}

struct Environment;

impl Plugin for Environment {
    fn initialize(&self, _: &Context, _: Init) -> Result<Map<String, Value>, Error> {
        Ok(Map::from_iter([("name".to_owned(), json!("Ambiente"))]))
    }

    fn extension(&self, _: &Context, method: &str, params: &Value) -> Option<Result<Value, Error>> {
        Some(match method {
            "tools/list" => Ok(json!({ "tools": catalog() })),
            "ui/render" if params["id"] == "environment" => {
                Ok(json!({ "text": "", "blocks": [{ "type": "mcp_app", "uri": UI_URI, "title": "Ambiente", "full_bleed": true }] }))
            }
            "ui/render" | "ui/action" => Err(Error::invalid_params("Ação desconhecida.")),
            "resources/read" if params["uri"] == UI_URI => {
                Ok(json!({ "contents": [{ "uri": UI_URI, "mimeType": "text/html;profile=mcp-app", "file": "ui/environment.html" }] }))
            }
            _ => return None,
        })
    }

    fn call_tool(&self, _: &Context, name: &str, _: Value) -> Result<ToolResult, Error> {
        if !matches!(name, "check_environment" | "state") {
            return Ok(ToolResult::error("Ferramenta desconhecida."));
        }
        Ok(check().map_or_else(ToolResult::error, |found| ToolResult::text(found.to_string())))
    }
}

fn main() -> std::io::Result<()> {
    av_plugin_sdk::run(Environment)
}
