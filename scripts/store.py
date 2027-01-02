#!/usr/bin/env python3
"""Confere os pacotes, registra as versões e monta o catálogo da loja do agent-vision.

    python3 scripts/store.py check          confere tudo, sem gravar
    python3 scripts/store.py lock           registra em catalog.lock.json as versões novas
    python3 scripts/store.py build <pasta>  grava os .tar.gz, as imagens da vitrine e o index.json

Regras:

- **Nada do pacote é executado.** Ele é lido como dado, e o que não está previsto é recusado.
- **Versão registrada não muda.** O pacote é montado byte a byte igual em qualquer máquina, então o SHA-256 do registro
  vale para o arquivo publicado.
- **O índice sai só do repositório.** O mesmo commit dá sempre o mesmo `index.json`.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tarfile
import zlib

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import art  # noqa: E402
import library  # noqa: E402
import plugin  # noqa: E402
import showcase  # noqa: E402
import theme  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RELEASES = "https://github.com/pedroluizmossi/agent-vision-store/releases/download"
SCHEMA = "agent-vision/package@1"
LICENSES = ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "CC0-1.0", "CC-BY-4.0")
FIELDS = ("schema", "id", "version", "name", "summary", "author", "license", "min_app", "items")
ID = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
SEMVER = re.compile(r"(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})")
RANGE = re.compile(r"\*|(<=?|=)" + SEMVER.pattern)
AUTHOR = re.compile(r"[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")
MAX_FILES = 200
MAX_BYTES = 20 * 1024 * 1024
MAX_TEXT = 64 * 1024


class StoreError(Exception):
    """Um ou mais problemas, um por linha."""


class _Loader(yaml.BaseLoader):
    """Todo valor vem como texto, para `1.0` e `no` não mudarem de tipo conforme o leitor. Sem âncora e sem chave repetida."""

    def compose_node(self, parent, index):
        event = self.peek_event()
        if getattr(event, "anchor", None) or getattr(event, "tag", None):
            raise yaml.constructor.ConstructorError(None, None, "âncora, alias e tag não são aceitos", event.start_mark)
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        keys = [key.value for key, _ in node.value]
        for key in keys:
            if not isinstance(key, str) or keys.count(key) > 1:
                raise yaml.constructor.ConstructorError(None, None, f"campo repetido ou inválido: {key}", node.start_mark)
        return super().construct_mapping(node, deep)


def number(version):
    return tuple(map(int, version.split(".")))


def _text(value, most):
    return isinstance(value, str) and 0 < len(value) <= most and value == value.strip() and value.isprintable()


def _both(value, most):
    return isinstance(value, dict) and set(value) == {"pt", "en"} and all(_text(text, most) for text in value.values())


def files_of(folder):
    """Os arquivos do pacote, em ordem: `[(caminho, bytes)]`. Link, arquivo oculto e nome estranho são recusados."""
    found, total = [], 0
    for path in sorted(folder.rglob("*"), key=lambda path: path.relative_to(folder).as_posix().encode()):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise StoreError(f"{name}: só arquivo comum e pasta entram no pacote")
        if not all(FILE.fullmatch(part) for part in name.split("/")) or len(name) > 90:
            raise StoreError(f"{name}: use letras sem acento, números, `.`, `_` e `-`, sem começar por ponto")
        if path.is_file():
            total += path.stat().st_size
            if len(found) == MAX_FILES or total > MAX_BYTES:
                raise StoreError(f"o pacote passa de {MAX_FILES} arquivos ou de {MAX_BYTES >> 20} MiB")
            found.append((name, path.read_bytes()))
    return found


# Um leitor por tipo: recebe o JSON do item e as imagens ao lado dele (nome e bytes) e devolve os problemas, o que vai para o índice
# e as imagens que o item usa.
TYPES = {
    "theme": lambda data, images: (theme.problems(data), {name: data[name] for name in ("colors", "code", "terminal", "style") if name in data} if isinstance(data, dict) else {}, set()),
    "skin": art.skin,
    "mascot": art.mascot,
}
# O plugin é uma pasta inteira, e vem sozinho no pacote: tem um leitor à parte (`read_plugin`).
PLUGIN = "plugin"
# O que vira algo do usuário no app (`library.py`): o servidor MCP, que também vem sozinho, e o que instrui os agents.
CONNECTION = "connection"
GUIDES = ("skill", "preset", "workflow")
# O ícone é só uma imagem, sem JSON do lado (`read_icon`).
ICON = "icon"
# A versão do agent-vision que conhece os ícones.
ICON_APP = "0.45.1"
ALL_TYPES = (*TYPES, ICON, PLUGIN, CONNECTION, *GUIDES)


def kind(item_type):
    """A classe de um tipo. A loja pergunta coisas diferentes de cada uma, então um pacote tem uma só."""
    return "look" if item_type in TYPES or item_type == ICON else "guide" if item_type in GUIDES else item_type


def read_item(item, files, min_app):
    """O JSON de um item, conferido pelo leitor do tipo dele: os problemas, o que vai para o índice e os arquivos que ele usa."""
    if not {"type", "id", "path"} <= set(item) <= {"type", "id", "path", "name"}:
        return ["o item tem os campos `type`, `id` e `path`, e `name` se não usar o nome do pacote"], {}, set()
    path = item["path"]
    if not isinstance(path, str) or path not in files:
        return [f"`{path}` não está no pacote"], {}, set()
    if "name" in item and not _both(item["name"], 40):
        return ["`name` do item: `pt` e `en`, até 40 caracteres"], {}, {path}
    try:
        data = json.loads(files[path].decode("utf-8")) if len(files[path]) <= MAX_TEXT else None
    except ValueError as error:
        return [f"{path}: {error}"], {}, {path}
    folder = path.rpartition("/")[0]
    prefix = f"{folder}/" if folder else ""
    images = {name[len(prefix):]: data for name, data in files.items() if name.startswith(prefix) and "/" not in name[len(prefix):]}
    found, extra, used = TYPES[item["type"]](data, images)
    if item["type"] == "theme" and not found and len(data) > 1 and SEMVER.fullmatch(str(min_app)):
        found = theme.problems(data, newer=number(min_app) >= number(theme.PARTS_APP))
    if item["type"] != "theme":
        extra = {"path": folder, **extra}
    if "name" in item:
        extra = {"name": item["name"], **extra}
    return [f"{path}: {problem}" for problem in found], extra, {path} | {prefix + name for name in used}


def read_icon(item, files, min_app):
    """Um ícone do app: `path` é a imagem. `theme` aponta um tema do mesmo pacote, que o app oferece junto."""
    if not {"type", "id", "path"} <= set(item) <= {"type", "id", "path", "name", "theme"}:
        return ["o item `icon` tem os campos `type`, `id` e `path`, e pode ter `name` e `theme`"], {}, set()
    path = item["path"]
    if not isinstance(path, str) or path not in files:
        return [f"`{path}` não está no pacote"], {}, set()
    if "name" in item and not _both(item["name"], 40):
        return ["`name` do item: `pt` e `en`, até 40 caracteres"], {}, {path}
    found = art.icon(path, files[path])
    if SEMVER.fullmatch(str(min_app)) and number(min_app) < number(ICON_APP):
        found.append(f"ícone só existe a partir do agent-vision {ICON_APP}: suba o `min_app` do package.yaml")
    folder, _, name = path.rpartition("/")
    extra = {"path": folder, "art": name} | {field: item[field] for field in ("name", "theme") if field in item}
    return [f"{path}: {problem}" for problem in found], extra, {path}


def read_plugin(item, files, version, min_app):
    """A pasta de um plugin, conferida por `plugin.py`. Todos os arquivos dela vão para o app."""
    if not {"type", "id", "path"} <= set(item) <= {"type", "id", "path", "needs"}:
        return ["o item `plugin` tem os campos `type`, `id` e `path`, e `needs` se ele precisa de algo instalado"], {}, set()
    path = item["path"]
    if not isinstance(path, str) or not all(FILE.fullmatch(part) for part in path.split("/")):
        return ["`path` do plugin é a pasta dele no pacote"], {}, set()
    if "needs" in item and not _both(item["needs"], 80):
        return ["`needs`: `pt` e `en`, até 80 caracteres"], {}, set()
    own = {name[len(path) + 1:]: data for name, data in files.items() if name.startswith(path + "/")}
    found, extra = plugin.plugin(own, item["id"], version, min_app)
    if "needs" in item:
        extra["needs"] = item["needs"]
    return [f"{path}: {problem}" for problem in found], {"path": path, **extra}, {f"{path}/{name}" for name in own}


def read_owned(item, files):
    """Um servidor MCP, uma skill, um preset ou um workflow."""
    optional = {"needs"} if item["type"] == CONNECTION else {"name"}
    if not {"type", "id", "path"} <= set(item) <= {"type", "id", "path"} | optional:
        return [f"o item `{item['type']}` tem os campos `type`, `id` e `path`, e pode ter `{min(optional)}`"], {}, set()
    path = item["path"]
    if not isinstance(path, str) or not all(FILE.fullmatch(part) for part in path.split("/")):
        return ["`path` é o caminho do item no pacote"], {}, set()
    if "name" in item and not _both(item["name"], 36 if item["type"] == "preset" else 40) or "needs" in item and not _both(item["needs"], 80):
        return ["`name` tem até 40 caracteres (36 num preset), e `needs`, até 80, em `pt` e `en`"], {}, set()
    if item["type"] == "skill":
        own = {name[len(path) + 1:]: data for name, data in files.items() if name.startswith(path + "/")}
        (found, extra), used = library.skill(own), {f"{path}/{name}" for name in own}
        extra = {"path": path, **extra}
    elif path not in files:
        return [f"`{path}` não está no pacote"], {}, set()
    elif item["type"] == "workflow":
        (found, extra), used = library.workflow(files[path], _Loader), {path}
        extra = {"path": path, **extra}
        if not path.endswith(".yaml"):
            found.append("o arquivo de um workflow termina em `.yaml`")
    else:
        found, extra = library.server(item["id"], files[path]) if item["type"] == CONNECTION else library.preset(files[path], _Loader)
        used = {path}
    extra |= {name: item[name] for name in ("name", "needs") if name in item}
    return [f"{path}: {problem}" for problem in found], extra, used


def load(folder):
    """Lê e confere um pacote. Devolve o manifesto, os arquivos e o que cada item põe no índice."""
    files = files_of(folder)
    by_name = dict(files)
    text = by_name.get("package.yaml")
    if text is None or len(text) > MAX_TEXT:
        raise StoreError("falta o `package.yaml`, ou ele passa de 64 KiB")
    try:
        manifest = yaml.load(text.decode("utf-8"), Loader=_Loader)  # noqa: S506 - só devolve texto, lista e mapa
    except (yaml.YAMLError, UnicodeDecodeError) as error:
        raise StoreError(f"package.yaml: {error}") from error
    if not isinstance(manifest, dict) or set(manifest) != set(FIELDS):
        given = set(manifest) if isinstance(manifest, dict) else set()
        lines = [f"package.yaml: falta `{name}`" for name in FIELDS if name not in given]
        raise StoreError("\n".join(lines + [f"package.yaml: campo desconhecido `{name}`" for name in sorted(given - set(FIELDS))]))
    checks = (
        (manifest["schema"] == SCHEMA, f"`schema` precisa ser `{SCHEMA}`"),
        (isinstance(manifest["id"], str) and ID.fullmatch(manifest["id"]) and len(manifest["id"]) <= 40, "`id`: minúsculas, números e hífens, até 40"),
        (manifest["id"] == folder.name, "`id` precisa ser o nome da pasta"),
        (isinstance(manifest["version"], str) and SEMVER.fullmatch(manifest["version"]), "`version`: três números, como 1.0.0"),
        (isinstance(manifest["min_app"], str) and SEMVER.fullmatch(manifest["min_app"]), "`min_app`: três números, como 0.41.0"),
        (_both(manifest["name"], 40), "`name`: `pt` e `en`, até 40 caracteres"),
        (_both(manifest["summary"], 160), "`summary`: `pt` e `en`, até 160 caracteres"),
        (isinstance(manifest["author"], str) and AUTHOR.fullmatch(manifest["author"]), "`author`: um usuário do GitHub"),
        (manifest["license"] in LICENSES, f"`license`: uma destas: {', '.join(LICENSES)}"),
        (isinstance(manifest["items"], list) and 0 < len(manifest["items"]) <= 20, "`items`: de 1 a 20 itens"),
    )
    found = [f"package.yaml: {message}" for good, message in checks if not good]
    items, used = [], {"package.yaml", "LICENSE", "README.md"}
    for item in manifest["items"] if isinstance(manifest["items"], list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str) or item["type"] not in ALL_TYPES:
            found.append(f"package.yaml: tipo de item desconhecido; aceitos: {', '.join(ALL_TYPES)}")
        elif not isinstance(item.get("id"), str) or not ID.fullmatch(item["id"]) or any(item["id"] == other["id"] for other in items):
            found.append("package.yaml: cada item precisa de um `id` próprio, com minúsculas, números e hífens")
        else:
            if item["type"] == PLUGIN:
                wrong, extra, paths = read_plugin(item, by_name, manifest["version"], manifest["min_app"])
            elif item["type"] == ICON:
                wrong, extra, paths = read_icon(item, by_name, manifest["min_app"])
            else:
                wrong, extra, paths = read_item(item, by_name, manifest["min_app"]) if item["type"] in TYPES else read_owned(item, by_name)
            found += wrong
            used |= paths
            items.append({"type": item["type"], "id": item["id"], **extra})
    if len(manifest["items"]) > 1 and any(isinstance(item, dict) and "name" not in item for item in manifest["items"]):
        found.append("package.yaml: num pacote com mais de um item, cada um precisa de `name`")
    kinds = {kind(item["type"]) for item in items}
    if len(kinds) > 1:
        found.append("package.yaml: aparência, plugin, servidor MCP e o que instrui os agents não vão no mesmo pacote")
    if len(items) > 1 and kinds & {PLUGIN, CONNECTION}:
        found.append(f"package.yaml: um {'plugin' if PLUGIN in kinds else 'servidor MCP'} vem sozinho no pacote")
    skills = {item["id"] for item in items if item["type"] == "skill"}
    for item in items:
        found += [f"package.yaml: o preset `{item['id']}` usa a skill `{name}`, que não está no pacote" for name in item.get("preset", {}).get("skills", []) if name not in skills]
    themes = {item["id"] for item in items if item["type"] == "theme"}
    found += [f"package.yaml: o ícone `{item['id']}` usa o tema `{item['theme']}`, que não está no pacote" for item in items if item["type"] == ICON and "theme" in item and item["theme"] not in themes]
    found += [f"{name}: nenhum item usa este arquivo" for name in by_name if name not in used]
    if found:
        raise StoreError("\n".join(found))
    return manifest, files, items


def archive(name, files):
    """O `.tar.gz` do pacote, igual em qualquer máquina: sem data nem dono, e com o gzip sem comprimir, porque o resultado
    da compressão muda com a versão da zlib."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path, data in files:
            member = tarfile.TarInfo(f"{name}/{path}")
            member.size, member.mode = len(data), 0o644
            tar.addfile(member, io.BytesIO(data))
    data = raw.getvalue()
    blocks = [data[at:at + 0xFFFF] for at in range(0, len(data), 0xFFFF)]
    stored = b"".join(struct.pack("<BHH", at == len(blocks) - 1, len(block), len(block) ^ 0xFFFF) + block for at, block in enumerate(blocks))
    return b"\x1f\x8b\x08\0\0\0\0\0\0\xff" + stored + struct.pack("<II", zlib.crc32(data), len(data) & 0xFFFFFFFF)


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def read_revoked(root):
    """`revoked.json`: as versões que o app desliga (`disable`) ou só avisa (`warn`), com o motivo."""
    entries = read_json(root / "revoked.json", [])
    for entry in entries if isinstance(entries, list) else [None]:
        good = isinstance(entry, dict) and set(entry) == {"id", "versions", "action", "reason"} and entry["action"] in ("disable", "warn")
        if not good or not ID.fullmatch(str(entry["id"])) or not RANGE.fullmatch(str(entry["versions"])) or not _both(entry["reason"], 300):
            raise StoreError("revoked.json: cada linha tem `id`, `versions` (`*`, `=1.0.0`, `<1.2.0` ou `<=1.2.0`), `action` e `reason` em pt e en")
    return entries


def scan(root):
    """Todos os pacotes do repositório, conferidos juntos para mostrar todos os problemas de uma vez."""
    packages, found = {}, []
    base = root / "packages"
    for folder in sorted(base.iterdir()) if base.is_dir() else []:
        try:
            if folder.is_symlink() or not folder.is_dir():
                raise StoreError("em `packages/` só entram pastas")
            manifest, files, items = load(folder)
            data = archive(manifest["id"], files)
            entry = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "min_app": manifest["min_app"]}
            packages[folder.name] = (manifest, items, data, entry)
        except StoreError as error:
            found += [f"{folder.name}: {line}" for line in str(error).splitlines()]
    if found:
        raise StoreError("\n".join(found))
    return packages


def read_yaml(path):
    data = path.read_bytes()
    if len(data) > MAX_TEXT:
        raise StoreError(f"{path.name}: passa de 64 KiB")
    try:
        return yaml.load(data.decode("utf-8"), Loader=_Loader)  # noqa: S506 - só devolve texto, lista e mapa
    except (yaml.YAMLError, UnicodeDecodeError) as error:
        raise StoreError(f"{path.name}: {error}") from error


def read_showcase(root, packages):
    """A vitrine (`vitrine/`): a página de cada pacote, as coleções, os destaques e as imagens, pelo SHA-256."""
    base, pages, media, found = root / "vitrine", {}, {}, []
    for name, (manifest, _, _, _) in packages.items():
        folder = base / name
        if not (folder / "page.yaml").is_file():
            found.append(f"{name}: falta a página dele, em `vitrine/{name}/page.yaml`")
            continue
        try:
            files = dict(files_of(folder))
            files.pop("page.yaml")
            wrong, pages[name], images = showcase.page(read_yaml(folder / "page.yaml"), files, manifest["version"])
            found += [f"vitrine/{name}: {line}" for line in wrong]
            media |= images
        except StoreError as error:
            found += [f"vitrine/{name}: {line}" for line in str(error).splitlines()]
    found += [f"vitrine/{path.name}: não é de nenhum pacote" for path in sorted(base.iterdir()) if path.name not in {*packages, "home.yaml"}] if base.is_dir() else []
    collections, featured = [], []
    if (base / "home.yaml").is_file():
        looks = {name: kind(items[0]["type"]) == "look" for name, (_, items, _, _) in packages.items()}
        wrong, collections, featured = showcase.home(read_yaml(base / "home.yaml"), looks)
        found += [f"vitrine/home.yaml: {line}" for line in wrong]
    if found:
        raise StoreError("\n".join(found))
    return pages, collections, featured, media


def locked(packages, lock):
    """O registro com as versões de agora. Recusa mudar uma versão registrada ou voltar para uma menor."""
    lock, found = {name: dict(versions) for name, versions in lock.items()}, []
    for name, (manifest, _, _, entry) in packages.items():
        versions, version = lock.setdefault(name, {}), manifest["version"]
        newer = [other for other in versions if number(other) > number(version)]
        if version in versions and versions[version] != entry:
            found.append(f"{name}: o conteúdo mudou e a versão continua {version}. Suba a versão")
        elif version not in versions and newer:
            found.append(f"{name}: {version} é menor que a {max(newer, key=number)}, já registrada")
        versions[version] = entry
    if found:
        raise StoreError("\n".join(found))
    return {name: dict(sorted(versions.items(), key=lambda pair: number(pair[0]))) for name, versions in sorted(lock.items())}


def kept(before, lock):
    """O registro só cresce: o que já estava em `before` continua igual."""
    gone = [f"{name} {version}" for name, versions in before.items() for version, entry in versions.items() if lock.get(name, {}).get(version) != entry]
    if gone:
        raise StoreError("catalog.lock.json: versão registrada não some nem muda: " + ", ".join(gone))


def index(packages, lock, revoked, shown, sequence, moment, local=None):
    """O `index.json`. Com `local`, os pacotes saem desse endereço e servem em qualquer versão do app: é só para testar."""
    out, (pages, collections, featured, _) = [], shown
    for name, (manifest, items, _, _) in packages.items():
        versions = [
            {
                "version": version, "min_app": "0.0.0" if local else entry["min_app"],
                "url": f"{local}/{name}-{version}.tar.gz" if local else f"{RELEASES}/{name}-{version}/{name}-{version}.tar.gz",
                "size": entry["size"], "sha256": entry["sha256"],
            }
            for version, entry in sorted(lock[name].items(), key=lambda pair: number(pair[0]), reverse=True)
        ]
        about = {key: manifest[key] for key in ("id", "name", "summary", "author", "license")}
        out.append({**about, "types": sorted({item["type"] for item in items}), "latest": manifest["version"], "versions": versions, "items": items, "page": pages[name]})
    return {"contract": 1, "sequence": sequence, "generated_at": moment, "packages": out, "revoked": revoked, "collections": collections, "featured": featured}


def dump(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description="Confere os pacotes e monta o catálogo da loja.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="confere tudo, sem gravar").add_argument("--base", help="commit de comparação: o registro dele não pode mudar")
    commands.add_parser("lock", help="registra as versões novas")
    build = commands.add_parser("build", help="grava os pacotes e o index.json")
    build.add_argument("output", type=Path)
    build.add_argument("--local", metavar="URL", help="para testar no app: o endereço de onde a pasta será servida, como http://127.0.0.1:8099")
    args = parser.parse_args(argv)
    path = root / "catalog.lock.json"
    try:
        packages, revoked, lock = scan(root), read_revoked(root), read_json(path, {})
        fresh = locked(packages, lock)
        if args.command == "lock":
            path.write_text(dump(fresh), encoding="utf-8")
            print(f"{len(packages)} pacotes registrados")
            return 0
        if fresh != lock or path.read_text(encoding="utf-8") != dump(fresh):
            raise StoreError("catalog.lock.json está desatualizado: rode `python3 scripts/store.py lock` e commite o resultado")
        shown = read_showcase(root, packages)
        if args.command == "check":
            if args.base:
                there = subprocess.run(["git", "-C", str(root), "show", f"{args.base}:catalog.lock.json"], capture_output=True, text=True)
                # Sem o commit não há como comparar. Só a falta do arquivo nele quer dizer que o registro está nascendo.
                git(root, "cat-file", "-e", f"{args.base}^{{commit}}")
                kept(json.loads(there.stdout) if there.returncode == 0 else {}, lock)
            print(f"{len(packages)} pacotes em ordem")
            return 0
        if git(root, "rev-parse", "--is-shallow-repository") == "true":
            raise StoreError("o número do catálogo é a conta de commits: baixe o histórico inteiro (`git fetch --unshallow`)")
        moment = datetime.fromtimestamp(int(git(root, "log", "-1", "--format=%ct")), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        args.output.mkdir(parents=True, exist_ok=True)
        for name, (manifest, _, data, _) in packages.items():
            (args.output / f"{name}-{manifest['version']}.tar.gz").write_bytes(data)
        for sha256, data in shown[3].items():
            (args.output / "media").mkdir(exist_ok=True)
            (args.output / "media" / f"{sha256}.webp").write_bytes(data)
        text = dump(index(packages, lock, revoked, shown, int(git(root, "rev-list", "--count", "HEAD")), moment, args.local))
        (args.output / "index.json").write_text(text, encoding="utf-8")
        print(f"{len(packages)} pacotes e o index.json em {args.output}")
        return 0
    except StoreError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
