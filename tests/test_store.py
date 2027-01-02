import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import store  # noqa: E402
import theme  # noqa: E402


class Base(unittest.TestCase):
    """Cada teste mexe numa cópia dos pacotes, num repositório git próprio."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # Os plugins têm os testes deles (`test_plugin.py`), e um passa de 8 MB.
        shutil.copytree(ROOT / "packages", self.root / "packages", ignore=shutil.ignore_patterns("*-plugin"))
        # As coleções citam plugins, que não estão aqui: `test_showcase.py` confere as de verdade.
        shutil.copytree(ROOT / "vitrine", self.root / "vitrine", ignore=shutil.ignore_patterns("*-plugin", "home.yaml"))
        (self.root / "revoked.json").write_text("[]")
        self.package = self.root / "packages" / "snow-theme"
        self.git("init", "-q")
        self.run_store("lock")
        self.commit("primeiro")

    def git(self, *args):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def run_store(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = store.main(list(args), self.root)
        return code, err.getvalue()

    def change(self, name, old, new):
        path = self.package / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def tell(self, version):
        """Conta na página o que a versão mudou, como a loja exige."""
        page = self.root / "vitrine" / self.package.name / "page.yaml"
        new = f"changes:\n  - {{ version: {version}, date: 2026-12-31, notes: [{{ pt: Mudou, en: Changed }}] }}\n"
        page.write_text(page.read_text(encoding="utf-8").replace("changes:\n", new), encoding="utf-8")

    def refused(self, reason, *args):
        code, error = self.run_store(*(args or ("lock",)))
        self.assertEqual(code, 1)
        self.assertIn(reason, error)


class Package(Base):
    def test_o_manifesto_e_estrito(self):
        for old, new, reason in (
            ("license: MIT\n", "", "falta `license`"),
            ("license: MIT\n", "license: MIT\nscript: rode.sh\n", "campo desconhecido `script`"),
            ("license: MIT\n", "license: Proprietary\n", "`license`: uma destas"),
            ("license: MIT\n", "license: MIT\nlicense: MIT\n", "campo repetido"),
            ("license: MIT\n", "license: &x MIT\n", "âncora"),
            ("version: 1.0.0", "version: 1.0", "`version`: três números"),
            ("id: snow-theme", "id: outro", "o nome da pasta"),
            ("pt: Neve", 'pt: "Ne\\u202Eve"', "`name`"),
            ("type: theme", "type: hologram", "tipo de item desconhecido"),
            ("path: theme.json", "path: [a]", "não está no pacote"),
            ("path: theme.json", "path: ../pines-theme/theme.json", "não está no pacote"),
        ):
            with self.subTest(new or old):
                original = (self.package / "package.yaml").read_bytes()
                self.change("package.yaml", old, new)
                self.refused(reason)
                (self.package / "package.yaml").write_bytes(original)

    def test_o_icone_pede_a_versao_certa_e_um_tema_do_mesmo_pacote(self):
        folder = self.root / "packages" / "owl-icon"
        folder.mkdir()
        (folder / "owl.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><path d="M0 0H8V8Z"/></svg>')
        shutil.copy(self.package / "theme.json", folder / "theme.json")
        manifest = (self.package / "package.yaml").read_text(encoding="utf-8").replace("id: snow-theme", "id: owl-icon").replace("min_app: 0.41.0", "min_app: 0.45.1")
        names = "name: { pt: Coruja, en: Owl }"
        owl = f"  - {{ type: icon, id: owl, path: owl.svg, theme: snow, {names} }}\n"
        good = manifest.replace("path: theme.json }", f"path: theme.json, {names} }}\n{owl}")
        (folder / "package.yaml").write_text(good, encoding="utf-8")
        _, _, items = store.load(folder)
        self.assertEqual(items[1], {"type": "icon", "id": "owl", "path": "", "art": "owl.svg", "name": {"pt": "Coruja", "en": "Owl"}, "theme": "snow"})
        for old, new, reason in (("0.45.1", "0.45.0", "a partir do agent-vision 0.45.1"), ("theme: snow", "theme: outro", "não está no pacote")):
            with self.subTest(reason):
                (folder / "package.yaml").write_text(good.replace(old, new), encoding="utf-8")
                with self.assertRaisesRegex(store.StoreError, reason):
                    store.load(folder)

    def test_recusa_o_que_nenhum_item_usa(self):
        (self.package / "instalar.sh").write_text("true")
        self.refused("instalar.sh: nenhum item usa este arquivo")

    def test_recusa_link_e_arquivo_oculto(self):
        (self.package / ".segredo").write_text("x")
        self.refused(".segredo")
        (self.package / ".segredo").unlink()
        (self.package / "LICENSE").symlink_to("/etc/hostname")
        self.refused("LICENSE: só arquivo comum")

    def test_mostra_os_problemas_de_todos_os_pacotes_juntos(self):
        self.change("package.yaml", "license: MIT\n", "")
        (self.root / "packages" / "vazio").mkdir()
        _, error = self.run_store("check")
        self.assertIn("snow-theme:", error)
        self.assertIn("vazio: falta o `package.yaml`", error)


class Theme(Base):
    def test_a_cor_so_aceita_numeros(self):
        for color in ("#ffffff", "oklch(0.5 0.1 20 / 0.5)", "oklch(1.2 0 0)", "oklch(0.5 0.9 0)", "red;} body{display:none", "oklch(0.5 0.1 20)\n", 3):
            with self.subTest(color):
                self.assertIsNone(theme.parse(color))
        self.assertEqual(theme.parse("oklch(0.5 0.1 20)"), (0.5, 0.1, 20))

    def test_o_contraste_e_o_do_app(self):
        # Os dois extremos e um par que o teste do app também mede.
        self.assertAlmostEqual(theme.contrast((1, 0, 0), (0, 0, 0)), 21, places=2)
        self.assertAlmostEqual(theme.contrast((0.5, 0.1, 20), (0.5, 0.1, 20)), 1)

    def test_texto_apagado_e_recusado_com_o_motivo(self):
        data = json.loads((self.package / "theme.json").read_text())
        data["colors"]["muted-foreground"][0] = "oklch(0.75 0.03 248)"
        (self.package / "theme.json").write_text(json.dumps(data))
        self.refused("modo claro: `muted-foreground` sobre `background` tem contraste")

    def test_cor_que_falta_ou_sobra(self):
        data = json.loads((self.package / "theme.json").read_text())
        data["colors"]["css"] = data["colors"].pop("ring")
        found = theme.problems(data)
        self.assertEqual(found, ["falta a cor `ring`", "cor desconhecida `css`"])
        self.assertEqual(theme.problems([]), ["o arquivo do tema tem o campo `colors` e pode ter `code`, `terminal` e `style`"])


class Lock(Base):
    def test_o_tema_pode_trazer_codigo_terminal_e_estilo(self):
        path, manifest = self.package / "theme.json", self.package / "package.yaml"
        data = json.loads(path.read_text())
        # Texto escuro no claro e claro no escuro: passa em todo fundo.
        readable = ["oklch(0.3 0.05 250)", "oklch(0.92 0.03 250)"]
        full = data | {"code": dict.fromkeys(theme.CODE, readable), "terminal": dict.fromkeys(theme.TERMINAL, readable), "style": {"radius": "none", "text-font": "ui"}}
        self.assertEqual(theme.problems(full), [])
        self.assertEqual(theme.problems(data, newer=False), [])
        for change, reason in (
            ({"code": {**full["code"], "comment": ["red", "red"]}}, "`code.comment` precisa de duas cores"),
            ({"code": {"comment": readable}}, "falta a cor `code.keyword`"),
            ({"code": []}, "`code` é um mapa de cores"),
            ({"code": {**full["code"], "tag": readable[::-1]}}, "`code.tag` sobre `background`"),
            ({"terminal": {**full["terminal"], "red": readable[::-1]}}, "`terminal.red` sobre `background`"),
            ({"style": {"radius": "theme"}}, "`style.radius`: use none, sm, md"),
            ({"style": {"radius": ["none"]}}, "`style.radius`: use"),
            ({"style": {"cursor": "x"}}, "estilo desconhecido `cursor`"),
            ({"css": "x"}, "pode ter `code`, `terminal` e `style`"),
        ):
            with self.subTest(reason):
                self.assertIn(reason, "\n".join(theme.problems(full | change)))
        # O preto some no escuro, e é assim mesmo.
        self.assertEqual(theme.problems(full | {"terminal": {**full["terminal"], "black": [readable[0], "oklch(0.25 0.02 250)"]}}), [])
        path.write_text(json.dumps(full))
        with self.assertRaisesRegex(store.StoreError, "só existem a partir do agent-vision 0.48.0"):
            store.load(self.package)
        manifest.write_text(manifest.read_text().replace("min_app: 0.41.0", "min_app: 0.48.0"))
        _, _, [item] = store.load(self.package)
        self.assertEqual({name: item[name] for name in full}, full)

    def test_mudar_sem_subir_a_versao_e_recusado(self):
        self.change("package.yaml", "Branco gelado", "Branco frio")
        self.refused("o conteúdo mudou e a versão continua 1.0.0")
        self.change("package.yaml", "version: 1.0.0", "version: 1.1.0")
        self.refused("está desatualizado", "check")
        self.assertEqual(self.run_store("lock")[0], 0)
        self.refused("conte primeiro o que mudou na 1.1.0", "check")
        self.tell("1.1.0")
        self.assertEqual(self.run_store("check")[0], 0)
        self.assertEqual(list(json.loads((self.root / "catalog.lock.json").read_text())["snow-theme"]), ["1.0.0", "1.1.0"])

    def test_versao_menor_que_a_registrada_e_recusada(self):
        self.change("package.yaml", "version: 1.0.0", "version: 0.9.0")
        self.refused("0.9.0 é menor que a 1.0.0")

    def test_o_registro_nao_perde_versao(self):
        base = self.git("rev-parse", "HEAD")
        (self.root / "catalog.lock.json").unlink()
        self.change("package.yaml", "Branco gelado", "Branco frio")
        self.run_store("lock")
        self.refused("versão registrada não some nem muda: snow-theme 1.0.0", "check", "--base", base)

    def test_base_que_nao_existe_nao_passa_em_silencio(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_store("check", "--base", "0" * 40)

    def test_tirar_o_pacote_mantem_o_registro(self):
        base = self.git("rev-parse", "HEAD")
        shutil.rmtree(self.package)
        shutil.rmtree(self.root / "vitrine" / self.package.name)
        self.assertEqual(self.run_store("check", "--base", base)[0], 0)


class Build(Base):
    def build(self, name="saida", *more):
        out = self.root.parent / f"{self.root.name}-{name}"
        self.addCleanup(shutil.rmtree, out, True)
        self.assertEqual(self.run_store("build", str(out), *more), (0, ""))
        return out

    def test_o_pacote_abre_e_o_indice_bate(self):
        import hashlib
        out = self.build()
        index = json.loads((out / "index.json").read_text(encoding="utf-8"))
        self.assertEqual((index["contract"], index["sequence"], index["revoked"]), (1, 1, []))
        snow = next(package for package in index["packages"] if package["id"] == "snow-theme")
        data = (out / "snow-theme-1.0.0.tar.gz").read_bytes()
        self.assertEqual(snow["versions"][0]["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(snow["versions"][0]["size"], len(data))
        self.assertEqual(snow["items"][0]["colors"]["primary"][0][:6], "oklch(")
        with tarfile.open(fileobj=io.BytesIO(gzip.decompress(data))) as tar:
            self.assertEqual(tar.getnames(), ["snow-theme/package.yaml", "snow-theme/theme.json"])
            self.assertEqual(tar.extractfile("snow-theme/theme.json").read(), (self.package / "theme.json").read_bytes())

    def test_o_catalogo_local_aponta_para_a_pasta_servida_e_vale_em_qualquer_app(self):
        out = self.build("local", "--local", "http://127.0.0.1:8099")
        version = json.loads((out / "index.json").read_text(encoding="utf-8"))["packages"][0]["versions"][0]
        self.assertEqual(version["min_app"], "0.0.0")
        name = version["url"].removeprefix("http://127.0.0.1:8099/")
        self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), version["sha256"])

    def test_o_mesmo_commit_da_o_mesmo_resultado(self):
        one, other = self.build("a"), self.build("b")
        for path in one.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (other / path.relative_to(one)).read_bytes())

    def test_a_versao_nova_vem_primeiro_e_o_numero_do_catalogo_cresce(self):
        self.change("package.yaml", "version: 1.0.0", "version: 1.10.0")
        self.tell("1.10.0")
        self.run_store("lock")
        self.commit("segundo")
        index = json.loads((self.build() / "index.json").read_text(encoding="utf-8"))
        snow = next(package for package in index["packages"] if package["id"] == "snow-theme")
        self.assertEqual([version["version"] for version in snow["versions"]], ["1.10.0", "1.0.0"])
        self.assertEqual((snow["latest"], index["sequence"]), ("1.10.0", 2))

    def test_o_arquivo_grande_passa_de_um_bloco(self):
        files = [("grande", bytes(range(256)) * 1000)]
        with tarfile.open(fileobj=io.BytesIO(gzip.decompress(store.archive("x", files)))) as tar:
            self.assertEqual(tar.extractfile("x/grande").read(), files[0][1])

    def test_revogado_vai_para_o_indice_e_e_conferido(self):
        entry = {"id": "snow-theme", "versions": "<1.1.0", "action": "disable", "reason": {"pt": "Teste", "en": "Test"}}
        (self.root / "revoked.json").write_text(json.dumps([entry]))
        self.assertEqual(json.loads((self.build() / "index.json").read_text())["revoked"], [entry])
        for wrong in ({"versions": "1.x"}, {"action": "apagar"}, {"reason": "Teste"}):
            (self.root / "revoked.json").write_text(json.dumps([{**entry, **wrong}]))
            self.refused("revoked.json", "check")


if __name__ == "__main__":
    unittest.main()
