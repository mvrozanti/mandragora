import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const [, , browser, url] = process.argv;
const { sizes, message, name, reply, signed } = JSON.parse(fs.readFileSync(0, "utf8"));
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "gpg-page-"));
const chrome = spawn(browser, ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const answer = { problems: [], sizes: {} };
const seconds = Number(process.env.GPG_BROWSER_SECONDS ?? 120);
let log = "";
chrome.stderr.on("data", (text) => (log += text));

// Races the whole test: a browser that died or hangs leaves every wait in it open.
const stopped = new Promise((_, stop) => {
  chrome.once("error", stop);
  chrome.once("close", (code, signal) => stop(new Error(`the browser ended (${signal ?? code}): ${log}`)));
  setTimeout(() => stop(new Error(`the browser was not done after ${seconds} s: ${log}`)), seconds * 1000);
});

async function main() {
  const control = await new Promise((found) => {
    chrome.stderr.on("data", () => {
      const address = log.match(/ws:\/\/\S+/);
      if (address) found(new URL(address[0]));
    });
  });
  const tabs = await (await fetch(`http://127.0.0.1:${control.port}/json/list`)).json();
  const socket = new WebSocket(tabs.find((tab) => tab.type === "page").webSocketDebuggerUrl);
  await new Promise((open) => (socket.onopen = open));
  const waiting = new Map();
  let last = 0;
  socket.onmessage = ({ data }) => {
    const note = JSON.parse(data);
    if (note.id) waiting.get(note.id)(note.result ?? {});
    else if (note.method === "Runtime.exceptionThrown") answer.problems.push(note.params.exceptionDetails.exception?.description ?? note.params.exceptionDetails.text);
    else if (note.method === "Log.entryAdded" && note.params.entry.level === "error" && !note.params.entry.url?.includes("/api/theme")) answer.problems.push(note.params.entry.text);
  };
  const call = (method, params = {}) => new Promise((done) => {
    waiting.set(++last, done);
    socket.send(JSON.stringify({ id: last, method, params }));
  });
  const ask = async (expression) => (await call("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result?.value;
  const until = async (expression) => {
    for (let i = 0; i < 100; i++) {
      if (await ask(expression)) return;
      await new Promise((later) => setTimeout(later, 100));
    }
    throw new Error("never happened: " + expression);
  };
  const click = async (id) => {
    const [x, y] = await ask(`(() => { const e = document.getElementById("${id}"); e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
    for (const type of ["mousePressed", "mouseReleased"]) await call("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
  };
  const type = async (id, text) => {
    await click(id);
    await call("Input.insertText", { text });
  };

  for (const domain of ["Page", "Runtime", "Log"]) await call(domain + ".enable");
  for (const [width, height] of sizes) {
    await call("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    await call("Page.navigate", { url });
    await until("document.readyState === 'complete' && !!document.getElementById('send')");
    answer.sizes[width] = await ask(`({
      sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      unseen: ["fingerprint", "message", "name", "reply", "send", "signed", "verdict-why", "cmd-import", "cmd-send", "pubkey"].filter((id) => !document.getElementById(id)?.checkVisibility()),
    })`);
  }
  await type("message", message);
  await type("name", name);
  await type("reply", reply);
  await click("send");
  await until("!document.getElementById('sent').hidden || document.getElementById('hint').classList.contains('bad')");
  answer.sealed = await ask("document.getElementById('sealed').textContent");
  await type("signed", signed);
  await until("document.getElementById('verdict-title').textContent !== ''");
  answer.verdict = await ask("document.getElementById('verdict-title').textContent");
  answer.signedText = await ask("document.getElementById('signed-text').textContent");
}

async function close() {
  if (!chrome.pid || chrome.exitCode !== null || chrome.signalCode !== null) return;
  const gone = new Promise((done) => chrome.once("exit", done));
  chrome.kill();
  const force = setTimeout(() => chrome.kill("SIGKILL"), 5000);
  await gone;
  clearTimeout(force);
}

Promise.race([main(), stopped])
  .catch((e) => answer.problems.push(e.message))
  .then(close)
  .then(() => fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5 }))
  .catch((e) => answer.problems.push(e.message))
  .finally(() => process.stdout.write(JSON.stringify(answer), () => process.exit(0)));
