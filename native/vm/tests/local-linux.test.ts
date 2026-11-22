// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeAll, expect, test } from "bun:test";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { localHarness, responseOf } from "./local-helpers.ts";
import type { LocalHarness } from "./local-helpers.ts";

const IMAGE_BYTES = new TextEncoder().encode("obraz chmurowy Debiana do testu");
const IMAGE_SHA = new Bun.CryptoHasher("sha512").update(IMAGE_BYTES).digest("hex");
let server: ReturnType<typeof Bun.serve>;
let sums = IMAGE_SHA + "  debian-13-genericcloud-amd64.qcow2\n";
let current: LocalHarness | null = null;

beforeAll(() => {
  server = Bun.serve({
    hostname: "127.0.0.1",
    port: 0,
    fetch: (request) => {
      const path = new URL(request.url).pathname;
      if (path === "/SHA512SUMS") return new Response(sums);
      if (path === "/debian-13-genericcloud-amd64.qcow2") return new Response(IMAGE_BYTES);
      return new Response("brak", { status: 404 });
    },
  });
});

afterAll(() => {
  server.stop(true);
});

afterEach(async () => {
  await current?.close();
  current = null;
  sums = IMAGE_SHA + "  debian-13-genericcloud-amd64.qcow2\n";
});

function linuxHarness(env: Record<string, string> = {}, permission?: (target: string) => { behavior: "allow" | "deny"; reason?: string }): LocalHarness {
  current = localHarness({ env: { DANACO_VM_LOCAL_LINUX_SOURCE_URL: "http://127.0.0.1:" + server.port + "/", ...env }, ...(permission === undefined ? {} : { permission }) });
  return current;
}

test("linux: pierwszy start buduje wzorzec Debiana 13 z obrazu sprawdzonego SHA-512 i cloud-init, a sesja dostaje gniazdo, port efemeryczny i etykiety", async () => {
  const local = linuxHarness();
  const started = await local.run("linux", { op: "start", queueS: 60, device: "", project: "" });
  expect(started.stderr).toBe("");
  expect(started.code).toBe(0);
  const response = responseOf(started);
  expect(response["katalog_pracy"]).toBe("/home/danaco/praca");
  expect(response["gniazdo"]).toBe(1);
  expect(response["sesja"]).toMatchObject({ zadanie: "s1", gniazdo: 1, gotowa: true, rola: "local", id: local.name("linux", "s1") });
  expect(started.progress).toContain("Pobieranie obrazu chmurowego Debiana 13");
  expect(started.progress.some((note) => note.startsWith("cloud-init"))).toBe(true);
  const stateDir = join(local.storage, "linux");
  expect(readFileSync(join(stateDir, "installed-software", "debian-13-genericcloud-amd64.qcow2"))).toEqual(Buffer.from(IMAGE_BYTES));
  const meta = JSON.parse(readFileSync(join(stateDir, "template", "WZORZEC.json"), "utf8")) as Record<string, unknown>;
  expect(meta["system"]).toBe("Debian 13 (trixie)");
  expect(String(meta["klucz"])).toStartWith("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5TEST danaco-code@");
  expect(existsSync(join(stateDir, "template-build"))).toBe(false);
  expect(statSync(join(local.storage, "ssh", "id_ed25519")).mode & 0o777).toBe(0o600);
  for (const directory of [local.storage, stateDir, join(stateDir, "sessions"), join(stateDir, "sessions", local.name("linux", "s1")), join(stateDir, "template")]) expect({ directory, mode: statSync(directory).mode & 0o777 }).toEqual({ directory, mode: 0o700 });
  const calls = local.calls();
  const templateRun = calls.find((call) => call.args[0] === "run" && call.args.includes(local.name("linux", "template")));
  const script = templateRun?.args.at(-1) ?? "";
  expect(script).toContain("python3 -m http.server 8123 --bind 127.0.0.1");
  expect(script).toContain("'-smbios' 'type=1,serial=ds=nocloud;s=http://10.0.2.2:8123/'");
  const sessionRun = calls.find((call) => call.args[0] === "run" && call.args.includes(local.name("linux", "s1")))?.args ?? [];
  expect(sessionRun).toContain("pl.danaco.vm.environment=linux");
  expect(sessionRun).toContain("pl.danaco.vm.session=s1");
  expect(sessionRun).toContain("pl.danaco.vm.form=local");
  expect(sessionRun).toContain("127.0.0.1::2222");
  expect(sessionRun).toContain("--device");
  expect(sessionRun.join(" ")).toContain("--cap-drop ALL --security-opt no-new-privileges");
  expect(sessionRun.join(" ")).toContain("-nic user,model=virtio-net-pci,hostfwd=tcp::2222-:22");
  const overlay = readFileSync(join(stateDir, "sessions", local.name("linux", "s1"), "dysk.qcow2"), "utf8");
  expect(overlay).toContain("/wzorzec/dysk.qcow2");
  expect(meta["pakiety"]).toContain("build-essential");

  const again = await local.run("linux", { op: "start", queueS: 60, device: "", project: "" });
  expect(responseOf(again)).toMatchObject({ juz_trwala: true, sesja: { zadanie: "s1", gotowa: true } });

  const status = responseOf(await local.run("linux", { op: "status" }));
  expect(status).toMatchObject({ strefa: "linux", forma: "local", gniazda: 2, kolejka: [], wzorzec: { jest: true, system: "Debian 13 (trixie)" } });
  expect(status["sesje"]).toEqual([expect.objectContaining({ zadanie: "s1", gniazdo: 1, gotowa: true })]);
  const pools = responseOf(await local.run("linux", { op: "pools" }, { vmSession: "" }));
  expect(Object.keys(pools)).toEqual(["linux"]);

  const stopped = await local.run("linux", { op: "stop" });
  expect(responseOf(stopped)).toEqual({ zakonczono: true, gniazdo: 1 });
  expect(existsSync(join(stateDir, "sessions", local.name("linux", "s1")))).toBe(false);
  expect(responseOf(await local.run("linux", { op: "stop" }))).toEqual({ sesja: null });
});

test("linux: polecenie, kod wyjścia, wiersze wyjścia, limit czasu z zatrzymaniem grupy procesów oraz przesył tar.gz w obie strony", async () => {
  const local = linuxHarness();
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).code).toBe(0);
  const echoed = await local.run("linux", { op: "exec", command: "echo pierwszy; echo drugi >&2; pwd", commandTimeoutS: 30, desktop: false });
  expect(echoed.code).toBe(0);
  expect(echoed.output).toEqual(["pierwszy", "drugi", expect.stringMatching(/home\/danaco\/praca$/)]);
  expect((await local.run("linux", { op: "exec", command: "exit 7", commandTimeoutS: 30, desktop: false })).code).toBe(7);
  const slow = await local.run("linux", { op: "exec", command: "sleep 20", commandTimeoutS: 1, desktop: false });
  expect(slow).toMatchObject({ code: 124, timedOut: true, stderr: "przekroczony czas polecenia (1 s)" });
  expect(local.scripts().at(-1)?.script).toContain("kill -KILL -\"$(cat /tmp/.danaco-exec-");
  expect((await local.run("linux", { op: "exec", command: " ", commandTimeoutS: 30, desktop: false })).stderr).toBe("polecenie musi mieć od 1 do 64000 znaków");

  const source = local.directory("source");
  mkdirSync(join(source, "src"), { recursive: true });
  writeFileSync(join(source, "src", "main.c"), "int main(void) { return 0; }\n");
  writeFileSync(join(source, "README"), "projekt\n");
  const uploaded = await local.run("linux", { op: "upload", sourceDir: source, replace: true });
  expect(responseOf(uploaded)).toEqual({ plikow: 2, bajtow: 37, katalog_pracy: "/home/danaco/praca", zastapiono: true, pominiete: [] });
  const work = join(local.root, "vm", local.name("linux", "s1"), "home", "danaco", "praca");
  expect(readFileSync(join(work, "src", "main.c"), "utf8")).toBe("int main(void) { return 0; }\n");
  expect(local.scripts().some((entry) => entry.script.includes("-mindepth 1 -delete"))).toBe(true);

  const target = local.directory("target");
  const fetched = await local.run("linux", { op: "download", paths: ["src", "README"], targetDir: target });
  expect(responseOf(fetched)).toEqual({ plikow: 2, bajtow: 37, pominiete: [] });
  expect(readFileSync(join(target, "src", "main.c"), "utf8")).toBe("int main(void) { return 0; }\n");
  const copies = readFileSync(join(local.root, "scp.jsonl"), "utf8").trim().split("\n").map((line) => JSON.parse(line) as { from: string; to: string });
  expect(copies.map((copy) => [copy.from.startsWith("danaco@127.0.0.1:/tmp/.danaco-transfer-"), copy.to.startsWith("danaco@127.0.0.1:/tmp/.danaco-transfer-")])).toEqual([[false, true], [true, false]]);
  expect(readdirSync(join(local.root, "vm", local.name("linux", "s1"), "tmp")).filter((name) => name.startsWith(".danaco-transfer-"))).toEqual([]);
  expect(readdirSync(join(local.storage, "linux", "sessions", local.name("linux", "s1"))).filter((name) => name.startsWith("transfer-"))).toEqual([]);

  const missing = await local.run("linux", { op: "download", paths: ["brak"], targetDir: target });
  expect(missing).toMatchObject({ code: 1, stderr: "nie znaleziono żadnej ze wskazanych ścieżek w /home/danaco/praca" });
  expect((await local.run("linux", { op: "download", paths: ["a;rm"], targetDir: target })).stderr).toBe('niedozwolona ścieżka wyników: "a;rm"');
  expect((await local.run("linux", { op: "download", paths: [], targetDir: target })).stderr).toBe("podaj od 1 do 50 ścieżek wyników względem /home/danaco/praca");
  expect((await local.run("linux", { op: "screenshot", targetFile: join(target, "ekran.png") })).stderr).toStartWith("pula linux to maszyna bez ekranu");
  expect((await local.run("linux", { op: "exec", command: "true", commandTimeoutS: 5, desktop: false }, { vmSession: "inna" })).stderr).toBe("brak Twojej sesji w strefie linux — zacznij od operacji start");
});

test("linux: archiwum wyników ponad limit jest odrzucane przed kopią scp, a plik tymczasowy maszyny znika", async () => {
  const local = linuxHarness({ DANACO_VM_LOCAL_RESULTS_MAX_MB: "0" });
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).code).toBe(0);
  const source = local.directory("source");
  writeFileSync(join(source, "wynik.txt"), "wynik\n");
  expect((await local.run("linux", { op: "upload", sourceDir: source, replace: false })).code).toBe(0);
  const target = local.directory("target");
  const refused = await local.run("linux", { op: "download", paths: ["wynik.txt"], targetDir: target });
  expect(refused).toMatchObject({ code: 1, stderr: "archiwum wyników ma 1 MB, limit 0 MB" });
  const copies = readFileSync(join(local.root, "scp.jsonl"), "utf8").trim().split("\n");
  expect(copies).toHaveLength(1);
  expect(readdirSync(target)).toEqual([]);
  expect(readdirSync(join(local.root, "vm", local.name("linux", "s1"), "tmp")).filter((name) => name.startsWith(".danaco-transfer-"))).toEqual([]);
});

test("linux: równoległe starty dzielą gniazda atomowo, a blokada budowy wzorca żywego procesu odrzuca drugą budowę", async () => {
  const local = linuxHarness({ DANACO_VM_LOCAL_SLOTS: "1" });
  const stateDir = join(local.storage, "linux");
  mkdirSync(stateDir, { recursive: true });
  writeFileSync(join(stateDir, "template.lock"), String(process.pid));
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).stderr).toBe("wzorzec linux jest właśnie budowany przez inną sesję; ponów start po zakończeniu budowy");
  expect(existsSync(join(stateDir, "slots", "1"))).toBe(false);
  writeFileSync(join(stateDir, "template.lock"), "999999999");
  const [first, second] = await Promise.all([
    local.run("linux", { op: "start", queueS: 60, device: "", project: "" }, { vmSession: "a" }),
    local.run("linux", { op: "start", queueS: 60, device: "", project: "" }, { vmSession: "b" }),
  ]);
  const results = [first, second].map((reply) => (reply.code === 0 ? "gotowa" : reply.stderr));
  expect(results.filter((text) => text === "gotowa")).toHaveLength(1);
  expect(results.find((text) => text !== "gotowa")).toMatch(/^(brak wolnego gniazda puli linux na tym hoście \(zajęte 1\/1(: [ab])?\)|wzorzec linux jest właśnie budowany przez inną sesję; ponów start po zakończeniu budowy)$/);
  expect(existsSync(join(stateDir, "template.lock"))).toBe(false);
  const owner = first.code === 0 ? "a" : "b";
  expect(readFileSync(join(stateDir, "slots", "1", "sesja"), "utf8")).toBe(local.name("linux", owner));
  expect((await local.run("linux", { op: "stop" }, { vmSession: owner })).code).toBe(0);
  expect(existsSync(join(stateDir, "slots", "1"))).toBe(false);
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" }, { vmSession: owner === "a" ? "b" : "a" })).code).toBe(0);
});

test("linux: limit gniazd hosta, sesja o nazwie spoza zapisu nazw kontenerów i podman z kontem hosta 0:0", async () => {
  const local = linuxHarness({ DANACO_VM_LOCAL_SLOTS: "1", DANACO_VM_LOCAL_RUNTIME: "podman" });
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" }, { vmSession: "Zadanie_1" })).code).toBe(0);
  const busy = await local.run("linux", { op: "start", queueS: 60, device: "", project: "" }, { vmSession: "drugie" });
  expect(busy.stderr).toBe("brak wolnego gniazda puli linux na tym hoście (zajęte 1/1: Zadanie_1)");
  const runs = local.calls().filter((call) => call.args[0] === "run");
  expect(runs.every((call) => call.kind === "podman")).toBe(true);
  const session = runs.find((call) => call.args.includes("-d") && call.args.some((arg) => arg.startsWith(local.name("linux", "zadanie-1-"))))?.args ?? [];
  expect(session.join(" ")).toContain("--user 0:0 --device " + local.kvm + " --group-add keep-groups");
  expect(session).toContain("pl.danaco.vm.session=Zadanie_1");
  expect(responseOf(await local.run("linux", { op: "stop" }, { vmSession: "Zadanie_1" }))).toEqual({ zakonczono: true, gniazdo: 1 });
});

test("linux: dwa konta na jednym demonie: ta sama sesja bez kolizji nazw, a wykaz, gniazda i zatrzymanie dotyczą tylko konta", async () => {
  const first = linuxHarness({ DANACO_VM_LOCAL_SLOTS: "1" });
  const second = localHarness({ env: { DANACO_VM_LOCAL_LINUX_SOURCE_URL: "http://127.0.0.1:" + server.port + "/", DANACO_TEST_VM_ROOT: first.root, DANACO_VM_LOCAL_SLOTS: "1" } });
  try {
    const start = { op: "start", queueS: 60, device: "", project: "" } as const;
    expect((await first.run("linux", start)).code).toBe(0);
    const other = await second.run("linux", start);
    expect(other.stderr).toBe("");
    expect(responseOf(other)["sesja"]).toMatchObject({ zadanie: "s1", gniazdo: 1, id: second.name("linux", "s1") });
    expect(second.name("linux", "s1")).not.toBe(first.name("linux", "s1"));
    expect(readdirSync(join(first.root, "containers")).filter((name) => !name.includes("template")).sort()).toEqual([first.name("linux", "s1") + ".json", second.name("linux", "s1") + ".json"].sort());
    for (const account of [first, second]) {
      expect(responseOf(await account.run("linux", { op: "status" }))["sesje"]).toEqual([expect.objectContaining({ zadanie: "s1", id: account.name("linux", "s1"), gotowa: true })]);
    }
    expect((await first.run("linux", { op: "stop" })).code).toBe(0);
    expect(existsSync(join(first.root, "containers", second.name("linux", "s1") + ".json"))).toBe(true);
    expect((await second.run("linux", { op: "exec", command: "echo drugie", commandTimeoutS: 30, desktop: false })).output).toEqual(["drugie"]);
  } finally {
    await second.close();
  }
});

test("linux: gniazdo sesji z martwym kontenerem i pozostawionym katalogiem zwalniają stan i start z komunikatem", async () => {
  const local = linuxHarness({ DANACO_VM_LOCAL_SLOTS: "1" });
  const stateDir = join(local.storage, "linux");
  const start = { op: "start", queueS: 60, device: "", project: "" } as const;
  expect((await local.run("linux", start, { vmSession: "a" })).code).toBe(0);
  const stored = join(local.root, "containers", local.name("linux", "a") + ".json");
  writeFileSync(stored, JSON.stringify({ ...(JSON.parse(readFileSync(stored, "utf8")) as Record<string, unknown>), running: false }));
  const taken = await local.run("linux", start, { vmSession: "b" });
  expect(taken).toMatchObject({ code: 0, stderr: "gniazdo 1 zwolnione: maszyna sesji a nie działa (kontener zatrzymany); katalog sesji zostaje do Stop albo ponownego Start tej sesji" });
  expect(existsSync(join(stateDir, "sessions", local.name("linux", "a")))).toBe(true);
  expect(readFileSync(join(stateDir, "slots", "1", "sesja"), "utf8")).toBe(local.name("linux", "b"));
  const lost = JSON.parse(readFileSync(join(stateDir, "sessions", local.name("linux", "a"), "session.json"), "utf8")) as Record<string, unknown>;
  expect(lost).toMatchObject({ session: "a", ready: false, lost: "kontener zatrzymany" });
  const exec = await local.run("linux", { op: "exec", command: "true", commandTimeoutS: 5, desktop: false }, { vmSession: "a" });
  expect(exec.stderr).toBe("maszyna sesji a nie działa (kontener zatrzymany), gniazdo zwolnione — zakończ sesję (Stop) albo zacznij od nowa (Start)");
  expect(responseOf(await local.run("linux", { op: "status" }))["sesje"]).toEqual([expect.objectContaining({ zadanie: "b", gniazdo: 1, gotowa: true })]);

  rmSync(join(local.root, "containers", local.name("linux", "b") + ".json"));
  const status = await local.run("linux", { op: "status" }, { vmSession: "a" });
  expect(status.stderr).toBe("gniazdo 1 zwolnione: maszyna sesji b nie działa (kontener usunięty); katalog sesji zostaje do Stop albo ponownego Start tej sesji");
  expect(responseOf(status)).toMatchObject({ sesje: [], maszyny: {} });
  expect(existsSync(join(stateDir, "slots", "1"))).toBe(false);
  expect((await local.run("linux", { op: "status" })).stderr).toBe("");
  const restarted = await local.run("linux", start, { vmSession: "a" });
  expect(restarted).toMatchObject({ code: 0, stderr: "" });
  expect(responseOf(restarted)["gniazdo"]).toBe(1);
  expect((await local.run("linux", { op: "stop" }, { vmSession: "b" })).code).toBe(0);
  expect(existsSync(join(stateDir, "sessions", local.name("linux", "b")))).toBe(false);
  expect(readFileSync(join(stateDir, "slots", "1", "sesja"), "utf8")).toBe(local.name("linux", "a"));
});

test("linux: zły skrót obrazu, brak cloud-init, odmowa bramki uprawnień i maszyna, która kończy pracę przy starcie", async () => {
  sums = "0".repeat(128) + "  debian-13-genericcloud-amd64.qcow2\n";
  let local = linuxHarness();
  const mismatch = await local.run("linux", { op: "start", queueS: 60, device: "", project: "" });
  expect(mismatch).toMatchObject({ code: 1, stderr: "skrót SHA-512 obrazu Debiana się nie zgadza — obraz usunięty" });
  expect(existsSync(join(local.storage, "linux", "installed-software", "debian-13-genericcloud-amd64.qcow2"))).toBe(false);
  expect(existsSync(join(local.storage, "linux", "sessions", local.name("linux", "s1")))).toBe(false);
  await local.close();

  sums = IMAGE_SHA + "  debian-13-genericcloud-amd64.qcow2\n";
  local = linuxHarness();
  local.mark("no-cloud-init");
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).stderr).toBe("maszyna wzorca nie przeszła cloud-init: Kernel panic");
  await local.close();

  local = linuxHarness({}, (target) => (target.startsWith("http://") ? { behavior: "deny", reason: "bez sieci" } : { behavior: "allow" }));
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).stderr).toBe("pobranie obrazu Debiana odrzucone przez bramkę uprawnień: bez sieci");
  await local.close();

  local = linuxHarness({}, () => ({ behavior: "deny" }));
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).stderr).toBe("pobranie obrazu docker.io/dockurr/windows@sha256:0cff9eb0e7aee9953e55bc682852ca4fdca233145a58ae1ec94f0b0c01a2ed30 odrzucone przez bramkę uprawnień");
  await local.close();

  local = linuxHarness();
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).code).toBe(0);
  expect((await local.run("linux", { op: "stop" })).code).toBe(0);
  local.mark("dies");
  expect((await local.run("linux", { op: "start", queueS: 60, device: "", project: "" })).stderr).toBe("maszyna zakończyła pracę przy starcie");
  expect(local.calls().filter((call) => call.args[0] === "run" && call.args.includes(local.name("linux", "template")))).toHaveLength(1);
});
