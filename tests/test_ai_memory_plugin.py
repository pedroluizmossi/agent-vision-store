"""Testes unitários do plugin ai-memory da loja (sem rede nem processo externo)."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

PLUGIN_DIR = Path(__file__).resolve().parents[1] / "packages" / "ai-memory-plugin" / "plugin"


def load_plugin():
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(PLUGIN_DIR))
    try:
        spec = importlib.util.spec_from_file_location("ai_memory_plugin_main", PLUGIN_DIR / "main.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(PLUGIN_DIR))
        sys.dont_write_bytecode = prev


class FakeCtx:
    def __init__(self, config=None):
        self.config = config or {"url": "http://127.0.0.1:49374"}
        self.calls = []
        self.coordinate = {"status": "missing"}  # O que o servidor diz do nome: um dict ou só o código HTTP.

    def http(self, method, url, headers=None, json=None, save=False):
        self.calls.append((method, url, headers or {}, json))
        if method == "GET":
            if isinstance(self.coordinate, int):
                return {"status": self.coordinate, "text": ""}
            return {"status": 200, "text": _dumps(self.coordinate)}
        msg_method = (json or {}).get("method")
        req_id = (json or {}).get("id")
        if msg_method == "initialize":
            return {
                "status": 200,
                "text": '{"jsonrpc":"2.0","id":%d,"result":{}}' % req_id,
                "headers": {"mcp-session-id": "sess-1"},
            }
        if msg_method == "notifications/initialized":
            return {"status": 202, "text": ""}
        if msg_method == "tools/list":
            payload = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {
                            "name": "memory_query",
                            "inputSchema": {
                                "type": "object",
                                "properties": {"query": {"type": "string"}, "project": {"type": "string"}},
                                "required": ["query", "project"],
                            },
                        },
                        {"name": "memory_write_page", "inputSchema": {"type": "object"}},
                        {"name": "memory_delete_page", "inputSchema": {"type": "object"}},
                    ]
                },
            }
            return {"status": 200, "text": _dumps(payload)}
        if msg_method == "tools/call":
            args = json["params"]["arguments"]
            payload = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": _dumps(args)}]},
            }
            return {"status": 200, "text": _dumps(payload)}
        raise AssertionError(f"método inesperado: {msg_method}")


def _dumps(value):
    return json.dumps(value, ensure_ascii=False)


class AiMemoryPluginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_plugin()

    def test_endpoint_e_parse_sse(self):
        self.assertEqual(self.mod.endpoint_of({}), "http://127.0.0.1:49374/mcp")
        self.assertEqual(self.mod.endpoint_of({"url": "http://127.0.0.1:49374/"}), "http://127.0.0.1:49374/mcp")
        self.assertEqual(self.mod.endpoint_of({"url": "https://mem.exemplo.com/mcp/"}), "https://mem.exemplo.com/mcp")
        sse = 'event: message\ndata: {"jsonrpc":"2.0","id":7,"result":{"ok":true}}\n\n'
        self.assertTrue(self.mod.parse_rpc_body(sse, 7)["result"]["ok"])

    def test_filtra_ferramentas_respeita_autonomia_e_fixa_projeto(self):
        plugin = self.mod.AiMemoryPlugin()
        ctx = FakeCtx()
        listed = plugin.extension(ctx, "tools/list", {"context": {}})
        self.assertEqual([t["name"] for t in listed["tools"]], ["memory_query", "memory_write_page"])
        self.assertTrue(listed["tools"][0]["annotations"]["readOnlyHint"])
        self.assertFalse(listed["tools"][1]["annotations"]["readOnlyHint"])
        self.assertNotIn("project", listed["tools"][0]["inputSchema"]["properties"])
        self.assertEqual(listed["tools"][0]["inputSchema"]["required"], ["query"])
        # Sessão MCP foi reenviada no tools/list.
        self.assertEqual(ctx.calls[2][2]["mcp-session-id"], "sess-1")

        # Tarefa somente leitura não grava.
        denied = plugin.extension(
            ctx,
            "tools/call",
            {"name": "memory_write_page", "arguments": {}, "context": {"autonomy": "read_only", "folder": "/repo/app"}},
        )
        self.assertTrue(denied["isError"])

        # Projeto informado pelo agent é sobrescrito pelo da tarefa. O daemon manda o projeto, e um provedor embutido, a pasta.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp, "meu-app")
            folder.mkdir()
            for context in ({"autonomy": "read_only", "folder": str(folder)}, {"project": {"path": str(folder), "remote": None}}):
                params = {"name": "memory_query", "arguments": {"query": "decisoes", "project": "alheio"}, "context": context}
                sent = json.loads(plugin.extension(ctx, "tools/call", params)["content"][0]["text"])
                self.assertEqual(sent, {"query": "decisoes", "workspace": "default", "project": "meu-app"})

        # account/test funciona e informa o endereço.
        tested = plugin.extension(ctx, "account/test", {})
        self.assertIn("127.0.0.1:49374/mcp", tested["note"])

    def refused(self, config, context):
        with self.assertRaisesRegex(Exception, "informe `project`"):
            self.mod.resolve_scope(config, context)

    def test_nome_do_remoto_igual_ao_do_ai_memory(self):
        # Os casos de `remote_identity_cases.json` do ai-memory 3.2.5, que os hooks de todas as CLIs seguem, e mais alguns.
        for url, identity in {
            "git@github.com:Acme/API.git": "github.com/acme/api",
            "git@github.com:acme/api": "github.com/acme/api",
            "https://github.com/acme/api/": "github.com/acme/api",
            "https://github.com/Acme/API.git/": "github.com/acme/api",
            "https://user:p@ss@github.com/acme/api": "github.com/acme/api",
            "https://user@github.com:443/Acme/API": "github.com/acme/api",
            "ssh://git@github.com:22/Acme/API.git": "github.com/acme/api",
            "git://github.com/acme/api": "github.com/acme/api",
            "  https://github.com/acme/api  ": "github.com/acme/api",
            "https://github.com//acme//api": "github.com/acme/api",
            "://github.com/acme/api": "github.com/acme/api",
            "https://gitlab.com/acme/group/subgroup/api.git": "gitlab.com/acme/group/subgroup/api",
            "https://github.com/acme/api.git.git": "github.com/acme/api.git",
            "/srv/git/api.git": "",
            "../irmao": "",
            "~/repos/api": "",
            "file:///srv/git/api.git": "",
            "file://localhost/srv/git/api.git": "",
            "C:\\repos\\api": "",
            "C:/repos/api": "",
            "https://github.com": "",
            "https://github.com/": "",
            "   ": "",
        }.items():
            self.assertEqual(self.mod.remote_identity(url), identity, url)
        for identity, name in {
            "github.com/acme/api": "acme-api",
            "gitlab.com/acme/group/api": "acme-group-api",
            "ssh.dev.azure.com/v3/acme/meu projeto/api": "v3-acme-meu-projeto-api",
            "": "",
        }.items():
            self.assertEqual(self.mod.remote_project(identity), name)

    def test_projeto_sai_do_marcador_do_remoto_ou_da_pasta(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "app")
            (repo / ".git" / "worktrees" / "w").mkdir(parents=True)
            (repo / "sub").mkdir()
            context = {"project": {"path": str(repo)}}
            subfolder = {"project": {"path": str(repo / "sub")}}
            scope = lambda config=None, ctx=context: self.mod.resolve_scope(config, ctx)
            marker = repo / ".ai-memory.toml"

            # Sem remoto, vale o nome da pasta. De uma subpasta, os hooks podem ir para o projeto de cima.
            self.assertEqual(scope(), ("default", "app", self.mod.FOLDER))
            self.refused({}, subfolder)
            marker.write_text('project_strategy = "repo-root"\n', encoding="utf-8")
            self.assertEqual(scope(ctx=subfolder), ("default", "app", self.mod.FOLDER))
            marker.unlink()

            config = repo / ".git" / "config"
            config.write_text('[remote "origin"]\n\turl = git@github.com:eu/app.git\n', encoding="utf-8")
            self.assertEqual(scope(), ("default", "eu-app", "github.com/eu/app"))
            config.write_text(config.read_text() + '[remote "upstream"]\n\turl = https://github.com/Dono/app\n[branch "x"]\n\turl = nada\n', encoding="utf-8")
            expected = ("default", "dono-app", "github.com/dono/app")
            self.assertEqual(scope(), expected)
            self.assertEqual(scope(ctx=subfolder), expected)

            # Uma worktree lê os remotos do repositório principal.
            tree = Path(tmp, "w")
            tree.mkdir()
            (tree / ".git").write_text(f"gitdir: {repo / '.git' / 'worktrees' / 'w'}\n", encoding="utf-8")
            (repo / ".git" / "worktrees" / "w" / "commondir").write_text("../..\n", encoding="utf-8")
            self.assertEqual(scope(ctx={"project": {"path": str(tree)}}), expected)

            marker.write_text('[capture]\nignore_paths = ["x"]\n', encoding="utf-8")
            self.assertEqual(scope(), expected)
            marker.write_text('workspace = "time"  # equipe\nproject   = "escolhido"\n', encoding="utf-8")
            self.assertEqual(scope({"workspace": "default"}), ("time", "escolhido", None))
            self.assertEqual(scope(ctx=subfolder), ("time", "escolhido", None))
            self.assertEqual(scope({"workspace": "default", "project": "fixo"}), ("default", "fixo", None))

            # O arquivo mais próximo com alguma configuração vale sozinho, e o que só tem `[capture]` não conta.
            inner = repo / "sub" / ".ai-memory.toml"
            inner.write_text("[capture]\n", encoding="utf-8")
            self.assertEqual(scope(ctx=subfolder), ("time", "escolhido", None))
            inner.write_text("[recall]\ndefault_global = true\n", encoding="utf-8")
            self.assertEqual(scope(ctx=subfolder), expected)

            # Nestes o servidor é que escolhe o nome.
            for text in ('identity = "acme/plataforma"\nproject = "x"\n', 'identity_style = "host_path"\n'):
                marker.write_text(text, encoding="utf-8")
                self.refused({}, context)
                self.assertEqual(scope({"project": "fixo"}), ("default", "fixo", None))

    def test_sem_ver_a_pasta_usa_o_remoto_do_daemon(self):
        remote = {"provider": "github", "host": "github.com", "owner": "Acme", "repo": "API"}
        project = {"path": "/nao/existe/app", "remote": remote}
        self.assertEqual(self.mod.resolve_scope({}, {"project": project}), ("default", "acme-api", "github.com/acme/api"))
        self.refused({}, {"project": {"path": "/nao/existe/app", "remote": None}})
        with self.assertRaises(Exception):
            self.mod.resolve_scope({}, {"project": None})

    def test_recusa_um_nome_que_no_servidor_e_de_outro_repositorio(self):
        ctx = FakeCtx()
        check = lambda origin: self.mod.McpClient().check_project(ctx, "http://127.0.0.1:49374/mcp", "default", "api", origin)
        remote = "github.com/acme/api"
        exact = {"status": "exact", "identity_source": "git_remote"}
        unclaimed = {"status": "ambiguous", "collision_reason": "unclaimed_identityless_project"}
        for origin, answers in {
            self.mod.FOLDER: [{"status": "missing"}, {"status": "exact", "identity_source": None}, 404],
            remote: [{"status": "missing"}, exact, {"status": "canonical_compat"}, unclaimed, 404, 403],
        }.items():
            for ctx.coordinate in answers:
                check(origin)
        sent = parse_qs(urlsplit(ctx.calls[-1][1]).query)
        self.assertEqual((sent["identity"], sent["identity_style"]), ([remote], ["path"]))
        for origin, answers in {
            self.mod.FOLDER: [exact, {"status": "legacy_compat", "identity_source": "git_remote"}, {"status": "ambiguous"}, 403],
            remote: [{"status": "legacy_compat"}, {"status": "ambiguous", "collision_reason": "cross_identity_occupied"}],
        }.items():
            for ctx.coordinate in answers:
                with self.assertRaisesRegex(Exception, "informe `project`"):
                    check(origin)

    def test_duas_pastas_com_o_mesmo_nome_nao_dividem_a_memoria(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin, ctx = self.mod.AiMemoryPlugin(), FakeCtx()
            plugin.initialize(ctx, {"data_dir": tmp})
            folders = [Path(tmp, side, "app") for side in ("a", "b")]
            for folder in folders:
                folder.mkdir(parents=True)

            def call(folder, config=None):
                context = {"project": {"path": str(folder)}, "config": config or {}}
                return plugin.extension(ctx, "tools/call", {"name": "memory_query", "arguments": {}, "context": context})

            self.assertNotIn("isError", call(folders[0]))
            self.assertNotIn("isError", call(folders[0]))
            self.assertTrue(call(folders[1])["isError"])
            self.assertFalse([c for c in ctx.calls[-1:] if c[0] == "POST"])
            self.assertNotIn("isError", call(folders[1], {"project": "app-b"}))
            # A pasta mudou de lugar: o nome fica livre.
            folders[0].rmdir()
            self.assertNotIn("isError", call(folders[1]))


if __name__ == "__main__":
    unittest.main()
