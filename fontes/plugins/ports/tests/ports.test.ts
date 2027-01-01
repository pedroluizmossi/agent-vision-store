// O Portas como o app o roda. O que pode ser encerrado tem os testes dele em `src/listing.rs`.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync } from "node:fs";
import { createServer, type AddressInfo } from "node:net";
import { test } from "node:test";
import { folder, start } from "../../search/tests/programa.ts";

const WINDOWS = process.platform === "win32";
const skip = !WINDOWS && "só no Windows";

test("encerrar não chega aos agents, e a tela é a do pacote", async () => {
  const { request, invoke, calls, stop } = await start("ports");
  const { tools } = (await request("tools/list", {})).result;
  assert.deepEqual(tools.filter((tool: any) => !tool._meta).map((tool: any) => [tool.name, tool.annotations.readOnlyHint]), [["list_ports", true]]);
  assert.deepEqual(tools.find((tool: any) => tool.name === "stop")._meta.ui.visibility, ["app"]);
  const [block] = (await request("ui/render", { id: "ports" })).result.blocks;
  const [page] = (await request("resources/read", { uri: block.uri })).result.contents;
  assert.ok(existsSync(new URL(page.file, folder("ports"))));
  if (!WINDOWS) assert.match((await invoke("list_ports")).error, /só funciona no Windows/);
  assert.deepEqual(calls, [], "não usa a API do agent-vision");
  await stop();
});

test("mostra quem ocupa a porta, e a linha de comando só vai para a tela", { skip }, async () => {
  const server = createServer().listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address() as AddressInfo;
  const { invoke } = await start("ports");
  const [forAgent] = (await invoke("list_ports", { port })).ports;
  assert.partialDeepStrictEqual(forAgent, { port, pid: process.pid, kind: "dev", exposed: false });
  assert.ok(!("command" in forAgent));
  assert.ok((await invoke("state")).ports.find((entry: any) => entry.port === port).command);
  server.close();
});

test("encerra só o programa que a tela mostrou", { skip }, async () => {
  const child = spawn(process.execPath, ["-e", "const s = require('net').createServer().listen(0, '127.0.0.1', () => console.log(s.address().port))"], { stdio: ["ignore", "pipe", "inherit"] });
  const port = Number(String((await once(child.stdout, "data"))[0]));
  const { invoke } = await start("ports");
  const entry = (await invoke("state")).ports.find((found: any) => found.port === port);
  const asked = { pid: entry.pid, started: entry.started, port };
  for (const wrong of [{ ...asked, started: entry.started + 1 }, { ...asked, port: port - 1 }, { ...asked, pid: process.pid }]) {
    assert.match((await invoke("stop", wrong)).error, /mudou de dono/);
  }
  assert.equal(child.exitCode, null);
  const gone = once(child, "exit");
  assert.deepEqual(await invoke("stop", asked), { stopped: true });
  await gone;
  assert.ok(!(await invoke("state")).ports.some((found: any) => found.port === port));
});
