// O Ambiente como o app o roda. As regras do diagnóstico têm os testes delas em `src/diagnosis.rs`.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { test } from "node:test";
import { folder, start } from "../../search/tests/programa.ts";

const WINDOWS = process.platform === "win32";

test("os agents só recebem a consulta, e a tela é a do pacote", async () => {
  const { request, stop } = await start("environment");
  const { tools } = (await request("tools/list", {})).result;
  const forAgents = tools.filter((tool: any) => !tool._meta);
  assert.deepEqual(forAgents.map((tool: any) => [tool.name, tool.annotations.readOnlyHint]), [["check_environment", true]]);
  const [block] = (await request("ui/render", { id: "environment" })).result.blocks;
  const [page] = (await request("resources/read", { uri: block.uri })).result.contents;
  assert.ok(existsSync(new URL(page.file, folder("environment"))));
  assert.ok((await request("ui/render", { id: "outra" })).error);
  await stop();
});

test("no Windows acha o Node que roda este teste, e fora dele diz que não funciona", async () => {
  const { invoke, calls } = await start("environment");
  const found = await invoke("check_environment");
  if (WINDOWS) {
    const node = found.tools.find((tool: any) => tool.id === "node");
    assert.deepEqual([node.state, node.version], ["ok", process.versions.node]);
    assert.ok(found.settings.every((setting: any) => typeof setting.ok === "boolean"));
  } else assert.match(found.error, /só funciona no Windows/);
  assert.deepEqual(calls, [], "não usa a API do agent-vision");
});
