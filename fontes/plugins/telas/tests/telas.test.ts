// As telas do Explorador, do Git, da Pesquisa, do Ambiente e do Portas, com o app e o daemon simulados: o HTML dos plugins roda como está.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, mock, test } from "node:test";
// @ts-expect-error O pacote não traz os tipos, e só este teste o usa direto.
import { JSDOM } from "jsdom";

const SPACE = "33333333-3333-3333-3333-333333333333";
const A = { id: "11111111-1111-1111-1111-111111111111", name: "alfa", path: "/dev/alfa" };
const B = { id: "22222222-2222-2222-2222-222222222222", name: "beta", path: "/dev/beta" };
type Tool = (args: any) => unknown;
let dom: any;
afterEach(() => { dom?.window.close(); dom = undefined; });

const has = (text: string, part: string) => assert.ok(text.includes(part), `falta "${part}" em "${text}"`);
const lacks = (text: string, part: string) => assert.ok(!text.includes(part), `sobrou "${part}" em "${text}"`);

const KIT = readFileSync(new URL("../kit.js", import.meta.url), "utf8").replaceAll("</script", "<\\/script");

/** Abre a tela com o projeto A no app. Uma ferramenta que devolve um erro responde como o plugin. */
async function open(plugin: string, tools: Record<string, Tool>, extra = {}) {
  let context: any = { locale: "pt-BR", theme: "dark", projectId: A.id, ...extra };
  const html = readFileSync(new URL(`../../../../packages/${plugin}-plugin/plugin/ui/${plugin}.html`, import.meta.url), "utf8")
    // Como o app: quem pede o kit o recebe antes dos próprios scripts.
    .replace(/(<meta name="agent-vision-ui"[\s\S]*?<body>)/, (head) => `${head}<script>${KIT}</script>`);
  const sent: any[] = [];
  let window: any;
  const send = (data: unknown) => window.dispatchEvent(new window.MessageEvent("message", { data, source: window }));
  dom = new JSDOM(html, {
    runScripts: "dangerously", pretendToBeVisual: true,
    beforeParse(w: any) {
      window = w;
      w.ResizeObserver = class { observe() {} disconnect() {} };
      // O que o kit usa e o jsdom não tem.
      w.CSS = { supports: () => false, escape: (text: string) => text.replace(/[^\w-]/g, (c) => `\\${c}`) };
      w.performance.getEntriesByType = () => [];
      w.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
      if (w.ElementInternals) for (const name of ["setFormValue", "setValidity"]) w.ElementInternals.prototype[name] ??= () => {};
      w.Element.prototype.checkVisibility = () => true;
      w.Element.prototype.getAnimations = () => [];
      w.Element.prototype.scrollIntoView = () => {};
      w.HTMLElement.prototype.showPopover = w.HTMLElement.prototype.hidePopover = () => {};
      w.postMessage = async (message: any) => {
        sent.push(message);
        // O app repete o contexto, com os campos do painel, logo depois de a tela se apresentar.
        if (message.method === "ui/notifications/initialized") return send({ jsonrpc: "2.0", method: "ui/notifications/host-context-changed", params: context });
        if (message.id === undefined || !message.method) return;
        const reply = (result: unknown) => send({ jsonrpc: "2.0", id: message.id, result });
        if (message.method === "ui/initialize") return reply({ hostContext: context });
        if (message.method !== "tools/call") return reply({});
        const { name, arguments: args } = message.params;
        try {
          reply({ content: [{ type: "text", text: JSON.stringify(await tools[name]?.(args) ?? {}) }] });
        } catch (error) { reply({ isError: true, content: [{ type: "text", text: (error as Error).message }] }); }
      };
    },
  });
  const $ = (id: string) => window.document.getElementById(id);
  const type = (id: string, value: string) => { $(id).value = value; $(id).dispatchEvent(new window.Event("input", { bubbles: true })); };
  const button = (text: string) => [...window.document.querySelectorAll("button")].find((el: any) => el.textContent === text) as any;
  const menu = async (path: string, item: string) => {
    const row = [...window.document.querySelectorAll('[role="treeitem"]')].find((el: any) => el.textContent.includes(path)) as any;
    row.dispatchEvent(new window.MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    // O menu do kit aparece um instante depois.
    const entry = () => button(item) ?? [...window.document.querySelectorAll('[data-slot="menu-item"]')].find((el: any) => el.textContent.trim() === item);
    for (let i = 0; i < 50 && !entry(); i++) await new Promise((resolve) => setTimeout(resolve, 10));
    entry().click();
  };
  const cited = () => sent.filter((m) => m.method === "ui/message").map((m) => m.params.content[0].text);
  const update = (next: object) => send({ jsonrpc: "2.0", method: "ui/notifications/host-context-changed", params: context = { ...context, ...next } });
  return { window, $, type, button, menu, cited, update };
}

const found = (text: string, count: number) => ({
  truncated: false, skipped: 0,
  files: [{ path: "src/a.ts", revision: "r1", matches: Array.from({ length: count }, (_, i) => ({ line: i + 1, before: "", hit: text, after: "" })) }],
});
const searchTools = (search: Tool, replace: Tool = () => ({ files: 1, matches: 1, failed: [] })) => ({
  state: () => ({
    projects: [A, B], workspaces: [{ id: SPACE, name: "Loja", projects: [A.id, B.id] }], while_typing: true,
    view: { fixed: null, match_case: false, whole_word: false, regex: false, preserve_case: false, tree: false, include: "", exclude: "" },
  }),
  search, replace,
});

test("Substituir tudo troca só o que a pergunta mostrou, mesmo se a pesquisa muda com ela aberta", async (t) => {
  const replace = mock.fn(() => ({ files: 1, matches: 2, failed: [] }));
  const { $, type, button } = await open("search", searchTools(({ text }) => found(text, text === "fooBar" ? 2 : 50), replace));
  $("showReplace").click();
  type("replacement", "novo");
  type("text", "fooBar");
  await t.waitFor(() => has($("count").textContent, "2"));
  $("replaceAll").click();
  await t.waitFor(() => assert.ok(button("Substituir")));
  type("text", "fo");
  type("replacement", "outro");
  await t.waitFor(() => has($("count").textContent, "50"));
  button("Substituir").click();
  await t.waitFor(() => assert.equal(replace.mock.callCount(), 1));
  assert.partialDeepStrictEqual((replace.mock.calls as any)[0].arguments[0], { text: "fooBar", replacement: "novo", files: [{ matches: [0, 1] }] });
});

test("clicar em Substituir tudo antes de a pesquisa nova chegar pergunta com a nova", async (t) => {
  const replace = mock.fn(() => ({ files: 1, matches: 50, failed: [] }));
  const { $, type, button, window } = await open("search", searchTools(({ text }) => found(text, text === "fooBar" ? 2 : 50), replace));
  $("showReplace").click();
  type("text", "fooBar");
  await t.waitFor(() => has($("count").textContent, "2"));
  type("text", "fo");
  $("replaceAll").click();
  await t.waitFor(() => has(window.document.querySelector('[data-slot="alert-dialog-description"]')?.textContent ?? "", "50"));
  button("Substituir").click();
  await t.waitFor(() => assert.equal(replace.mock.callCount(), 1));
  assert.partialDeepStrictEqual((replace.mock.calls as any)[0].arguments[0], { text: "fo", replacement: "" });
});

test("mudar o texto pesquisa na hora, e a resposta velha não entra na lista", async (t) => {
  const answers = new Map<string, () => void>();
  const search = mock.fn(({ text }) => new Promise((resolve) => answers.set(text, () => resolve(found(text, text === "nova" ? 7 : 3)))));
  const { $, type } = await open("search", searchTools(search));
  for (const text of ["v1", "v2", "v3"]) {
    type("text", text);
    await t.waitFor(() => assert.ok(answers.has(text)));
  }
  // Três de uma vez é o teto: a próxima espera um lugar, e a que ficou velha na fila nem sai.
  type("text", "pulada");
  await new Promise((resolve) => setTimeout(resolve, 400));
  type("text", "nova");
  await new Promise((resolve) => setTimeout(resolve, 400));
  assert.equal(search.mock.callCount(), 3);
  answers.get("v1")!();
  await t.waitFor(() => assert.ok(answers.has("nova")));
  answers.get("nova")!();
  await t.waitFor(() => has($("count").textContent, "7 resultados"));
  answers.get("v2")!();
  answers.get("v3")!();
  await new Promise((resolve) => setTimeout(resolve, 50));
  has($("count").textContent, "7 resultados");
  assert.deepEqual(search.mock.calls.map((c) => c.arguments[0].text), ["v1", "v2", "v3", "nova"]);
});

test("uma lista enorme só tem no documento as linhas à vista, e as opções vão na pesquisa", async (t) => {
  const search = mock.fn(({ text }) => found(text, 2000));
  const { $, type, window } = await open("search", searchTools(search));
  type("text", "alvo");
  await t.waitFor(() => has($("count").textContent, "2.000"));
  const rows = () => [...window.document.querySelectorAll("ui-tree-item")] as any[];
  assert.ok(rows().length > 10 && rows().length < 100, String(rows().length));
  assert.deepEqual([rows()[0].getAttribute("aria-level"), rows()[1].getAttribute("aria-level"), rows()[1].getAttribute("aria-setsize")], ["1", "2", "2000"]);
  $("regex").click();
  await t.waitFor(() => assert.equal(search.mock.callCount(), 2));
  assert.equal((search.mock.calls as any)[1].arguments[0].regex, true);
  assert.equal($("regex").getAttribute("aria-pressed"), "true");
  $("collapse").click();
  assert.equal(rows().length, 1);
});

test("com vários projetos, pesquisa junto e mostra na ordem deles", async (t) => {
  const answers = new Map<string, () => void>();
  const search: Tool = ({ text, project }) => new Promise((resolve) => answers.set(project, () => resolve(found(text, project === A.id ? 2 : 5))));
  const { $, type } = await open("search", searchTools(search), { "agent-vision/workspace": { id: SPACE, name: "Loja", projects: [A.id, B.id] } });
  type("text", "alvo");
  await t.waitFor(() => assert.equal(answers.size, 2));
  answers.get(B.id)!();
  await new Promise((resolve) => setTimeout(resolve, 50));
  lacks($("count").textContent, "resultados");
  answers.get(A.id)!();
  await t.waitFor(() => has($("count").textContent, "7 resultados"));
  assert.ok($("list").textContent.indexOf("alfa") < $("list").textContent.indexOf("beta"));
});

test("Citar leva o caminho inteiro, na Pesquisa e no Git", async (t) => {
  const search = await open("search", searchTools(({ text }) => found(text, 1)));
  search.type("text", "alvo");
  await t.waitFor(() => has(search.$("count").textContent, "1"));
  await search.menu("alvo", "Citar na conversa");
  assert.deepEqual(search.cited(), ["/dev/alfa/src/a.ts:1"]);
  dom.window.close();
  const git = await open("git", {
    state: () => ({ projects: [A, B], workspaces: [], refresh: 0, view: { fixed: null, all: false, closed: [], split: null, graphs: {} } }),
    status: () => ({ repos: [{ project: A.id, git: true, truncated: true, branch: "main", files: [{ path: "src/b.ts", status: "modified" }] }] }),
    graph: () => ({ git: true, tips: "t", head: null, branch: "main", commits: [], more: false }),
  });
  await t.waitFor(() => has(git.$("changesList").textContent, "b.ts"));
  // Uma lista cortada avisa.
  has(git.$("changesList").textContent, "Só os primeiros arquivos aparecem.");
  await git.menu("b.ts", "Citar na conversa");
  assert.deepEqual(git.cited(), ["/dev/alfa/src/b.ts"]);
});

test("o Git abre um commit, mostra os arquivos dele e só desenha as linhas à vista", async (t) => {
  const id = (i: number) => String(i).padStart(40, "a");
  const commits = Array.from({ length: 2000 }, (_, i) => ({ id: id(i), summary: `commit ${i}`, author: "Ana", time: "2026-01-01T00:00:00Z", column: 0, color: 0, kind: "commit", lines: [[0, 0, "bottom", 0]], below: [0] }));
  const commit = mock.fn(() => ({ message: "commit 0\n\nO motivo.", author: "Ana", time: "2026-01-01T00:00:00Z", truncated: false, files: [{ path: "src/b.ts", status: "modified" }] }));
  const { $, window } = await open("git", {
    state: () => ({ projects: [A, B], workspaces: [], refresh: 0, view: { fixed: null, all: false, closed: [], split: null, graphs: {} } }),
    status: ({ projects }) => ({ repos: projects.map((project: string) => ({ project, git: true, truncated: false, branch: "main", files: [] })) }),
    graph: () => ({ git: true, tips: "t", head: id(0), branch: "main", commits, more: false }), commit,
  });
  await t.waitFor(() => has($("graphList").textContent, "commit 0"));
  const rows = () => [...$("graphList").querySelectorAll("ui-tree-item")] as any[];
  assert.ok(rows().length > 10 && rows().length < 100, String(rows().length));
  assert.equal(rows()[0].getAttribute("aria-setsize"), "2000");
  rows()[0].firstElementChild.click();
  await t.waitFor(() => has($("graphList").textContent, "b.ts"));
  has($("graphList").textContent, "O motivo.");
  assert.partialDeepStrictEqual((commit.mock.calls as any)[0].arguments[0], { project: A.id, id: id(0) });
  assert.deepEqual([rows()[0].getAttribute("aria-expanded"), rows()[1].getAttribute("aria-level")], ["true", "2"]);
  // Trocar de projeto não redesenha o grafo do anterior.
  const errors: unknown[] = [];
  window.addEventListener("error", (event: any) => errors.push(event.message));
  $("project").dispatchEvent(new window.CustomEvent("valuechange", { detail: { value: B.id }, cancelable: true }));
  await new Promise((done) => setTimeout(done, 50));
  await t.waitFor(() => has($("graphList").textContent, "commit 0"));
  assert.deepEqual(errors, []);
  rows()[0].firstElementChild.click();
  await t.waitFor(() => assert.equal((commit.mock.calls as any).at(-1).arguments[0].project, B.id));
});

test("sem projeto aberto no app, o Git só mostra a escolha da pasta", async (t) => {
  const { $ } = await open("git", {
    state: () => ({ projects: [A], workspaces: [], refresh: 0, view: { fixed: null, all: false, closed: [], split: null, graphs: {} } }),
  }, { projectId: null });
  await t.waitFor(() => assert.equal($("pick").hidden, false));
  has($("pick").textContent, "alfa");
  assert.deepEqual(["note", "branch", "panes"].map((id) => $(id).hidden), [true, true, true]);
});

const explorerTools = (extra: Record<string, Tool>) => ({
  state: () => ({ projects: [A, B], workspaces: [], refresh: 0, theme: "none", view: { fixed: null, expanded: {} } }),
  status: () => ({ git: true, truncated: false, files: [] }),
  ...extra,
});

test("o Explorador avisa de novo quando outro projeto falha com o mesmo erro", async (t) => {
  const { $ } = await open("explorer", explorerTools({ list: () => { throw new Error("sem acesso"); } }));
  await t.waitFor(() => assert.equal($("toast").hidden, false));
  $("toast").click();
  assert.equal($("toast").hidden, true);
  const change = (value: string) => { $("project").value = value; $("project").onchange({ target: $("project") }); };
  change(B.id);
  await t.waitFor(() => assert.equal($("toast").hidden, false));
  assert.equal($("toast").textContent, "sem acesso");
});

test("excluir com a busca aberta tira o arquivo do resultado", async (t) => {
  let files = ["velho.ts", "outro.ts"];
  const search = mock.fn(() => ({ truncated: false, files: files.map((name) => [name, "", A.id]) }));
  const { $, type, menu, button } = await open("explorer", explorerTools({
    list: ({ paths }) => ({ dirs: paths.map((path: string) => ({ path, truncated: false, entries: files.map((name) => [name, 0, ""]) })) }),
    search,
    trash: ({ path }) => { files = files.filter((name) => name !== path); return {}; },
  }));
  await t.waitFor(() => has($("tree").textContent, "velho.ts"));
  type("search", "ts");
  await t.waitFor(() => assert.ok(search.mock.callCount()));
  await new Promise((done) => setTimeout(done, 20));
  await menu("velho.ts", "Excluir");
  button("Excluir").click();
  await t.waitFor(() => lacks($("tree").textContent, "velho.ts"));
  has($("tree").textContent, "outro.ts");
});

test("a troca em vários projetos não muda de busca no meio", async (t) => {
  let free = () => {};
  const replace = mock.fn(async () => { await new Promise<void>((done) => { free = done; }); return { files: 1, matches: 1, failed: [] }; });
  const { $, type, button } = await open("search", searchTools(({ text }) => found(text, 1), replace), { "agent-vision/workspace": { id: SPACE, name: "Loja", projects: [A.id, B.id] } });
  $("showReplace").click();
  type("replacement", "novo");
  type("text", "fooBar");
  await t.waitFor(() => has($("count").textContent, "2 projetos"));
  $("replaceAll").click();
  await t.waitFor(() => assert.ok(button("Substituir")));
  button("Substituir").click();
  await t.waitFor(() => assert.equal(replace.mock.callCount(), 1));
  type("text", "fo");
  type("replacement", "");
  free();
  await t.waitFor(() => assert.equal(replace.mock.callCount(), 2));
  free();
  assert.deepEqual((replace.mock.calls as any).map(({ arguments: [args] }: any) => [args.project, args.text, args.replacement]), [[A.id, "fooBar", "novo"], [B.id, "fooBar", "novo"]]);
});

test("um projeto removido sai do espaço à vista, no Explorador e no Git, sem quebrar a tela", async (t) => {
  for (const plugin of ["explorer", "git"]) {
    let projects = [A, B];
    const state = () => ({
      projects, workspaces: [{ id: SPACE, name: "Loja", projects: [A.id, B.id] }], refresh: 0, theme: "none",
      view: { fixed: `ws:${SPACE}`, expanded: {}, all: false, closed: [], split: null, graphs: {} },
    });
    const status = mock.fn(({ projects }: any) => (projects
      ? { repos: projects.map((project: string) => ({ project, git: true, truncated: false, branch: "main", files: [{ path: "a.ts", status: "modified" }] })) } : { files: [] }));
    const { $, update } = await open(plugin, {
      state, status, list: ({ paths }) => ({ dirs: paths.map((path: string) => ({ path, truncated: false, entries: [["a.ts", 0, ""]] })) }),
      graph: () => ({ git: true, tips: "t", head: null, branch: "main", commits: [], more: false }),
    }, { "agent-vision/projects-revision": 0 });
    const list = $(plugin === "git" ? "changesList" : "tree");
    await t.waitFor(() => has(list.textContent, "beta"));
    projects = [A];
    update({ "agent-vision/projects-revision": 1 });
    await t.waitFor(() => lacks(list.textContent, "beta"));
    has(list.textContent, "alfa");
    if (plugin === "explorer") assert.equal($("toast").hidden, true);
    else assert.equal(dom.window.document.querySelector('[data-slot="toast"]'), null);
    dom.window.close();
  }
});

test("Novo arquivo depois de uma busca nasce ao lado do arquivo escolhido, no projeto dele", async (t) => {
  const create = mock.fn(() => ({}));
  const { $, type, window } = await open("explorer", {
    ...explorerTools({
      list: ({ paths }) => ({ dirs: paths.map((path: string) => ({ path, truncated: false, entries: path ? [["alvo.ts", 0, ""]] : [["src", 1, ""]] })) }),
      search: () => ({ truncated: false, files: [["src/alvo.ts", "", B.id]] }), create,
    }),
    state: () => ({ projects: [A, B], workspaces: [{ id: SPACE, name: "Loja", projects: [A.id, B.id] }], refresh: 0, theme: "none", view: { fixed: `ws:${SPACE}`, expanded: {} } }),
  });
  await t.waitFor(() => has($("tree").textContent, "src"));
  type("search", "alvo");
  await t.waitFor(() => has($("tree").textContent, "alvo.ts"));
  $("newFile").click();
  const input: any = await t.waitFor(() => { const el = $("tree").querySelector("input"); assert.ok(el); return el; });
  input.value = "novo.ts";
  input.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter" }));
  await t.waitFor(() => assert.ok(create.mock.callCount()));
  assert.partialDeepStrictEqual((create.mock.calls as any)[0].arguments[0], { project: B.id, path: "src/novo.ts" });
});

const port = (port: number, name: string, kind: string, extra = {}) => ({ port, pid: port + 1, name, kind, exposed: false, path: null, command: `"C:\\x\\${name}" serve ${port}`, started: 1_700_000_000_000, ...extra });

test("o Portas só encerra depois do sim, e não oferece isso no Windows nem no agent-vision", async (t) => {
  const stop = mock.fn(() => ({ stopped: true }));
  const { $, type, window } = await open("ports", { state: () => ({ ports: [port(3000, "node.exe", "dev"), port(7317, "av.exe", "agent_vision"), port(135, "<b>svchost</b>", "system")] }), stop });
  await t.waitFor(() => has($("body").textContent, "3000"));
  const stops = [...window.document.querySelectorAll(".stop")] as any[];
  assert.deepEqual(stops.map((button) => button.getAttribute("aria-label")), ["Encerrar node, porta 3000"]);
  has($("body").textContent, "<b>svchost</b>");
  assert.equal($("body").querySelector("li p").textContent, "serve 3000");
  const dialog = () => window.document.querySelector('[data-slot="alert-dialog-description"]');
  const answer = (text: string) => ([...window.document.querySelectorAll("button")].filter((el: any) => el.textContent.trim() === text && !el.classList.contains("stop")).at(-1) as any).click();
  stops[0].click();
  await t.waitFor(() => has(dialog()?.textContent ?? "", "3000"));
  answer("Cancelar");
  // A resposta do kit chega um instante depois do clique.
  await new Promise((done) => setTimeout(done, 200));
  assert.equal(stop.mock.callCount(), 0);
  stops[0].click();
  await t.waitFor(() => assert.ok(dialog()));
  answer("Encerrar");
  await t.waitFor(() => assert.equal(stop.mock.callCount(), 1));
  assert.partialDeepStrictEqual((stop.mock.calls as any)[0].arguments[0], { pid: 3001, started: 1_700_000_000_000, port: 3000 });
  type("filter", "9999");
  has($("body").textContent, "Ela está livre");
});

test("o Ambiente junta num aviso só o que depende de reabrir o app, e fala inglês", async (t) => {
  const tool = (id: string, state: string, extra = {}) => ({ id, name: id, group: "base", state, path: `C:\\${id}.exe`, version: "1.0", install: `winget install ${id}`, ...extra });
  const state = () => ({ windows: "Windows 11", tools: [tool("git", "restart"), tool("gh", "restart"), tool("node", "ok"), tool("docker", "missing", { path: null, version: null })], settings: [{ id: "long_paths", ok: false, detail: "", fix: "comando", admin: true }] });
  const { $, update } = await open("environment", { state });
  await t.waitFor(() => has($("body").textContent, "2 ferramentas"));
  assert.equal($("body").textContent.split("Reabra o agent-vision").length, 2);
  for (const text of ["1 pronta", "2 pontos de atenção", "1 não instalada", "winget install docker", "administrador"]) has($("body").textContent, text);
  update({ locale: "en-US" });
  await t.waitFor(() => has($("body").textContent, "Reopen agent-vision"));
  lacks($("body").textContent, "Resolva");
});
