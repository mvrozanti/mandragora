// The trade.mvr.ac page (static/index.html) against made-up machine.json data: it loads, every control redraws
// what it should, nothing reads "undefined" or "NaN", and a failed fetch says so. The data is synthetic on purpose:
// this repo is public and the real file carries private amounts.
//   node nix/hosts/mandragora-vps/compose/trade/test/page.test.mjs
// Needs happy-dom; HAPPY_DOM points at its lib/index.js (default: ~/Projects/claude-devtools/node_modules).
import fs from "fs";
import path from "path";
import {fileURLToPath, pathToFileURL} from "url";

const here = path.dirname(fileURLToPath(import.meta.url));
const lib = process.env.HAPPY_DOM || `${process.env.HOME}/Projects/claude-devtools/node_modules/happy-dom/lib/index.js`;
const {Window} = await import(pathToFileURL(lib).href);
const html = fs.readFileSync(path.join(here, "../static/index.html"), "utf8")
  .replace(/<script src="\/theme.js"[^>]*><\/script>/, "").replace(/<link [^>]*>/g, "");

function fixture() {
  const iso = t => new Date(t).toISOString().slice(0, 10), D = 864e5, t0 = Date.UTC(2012, 0, 1), today = Date.UTC(2026, 11, 20);
  const n = Math.round((today - t0) / D) + 1;
  const brl = [...Array(n)].map((_, i) => Math.round(20 * Math.exp(i / 520) * (1 + 0.3 * Math.sin(i / 200))));
  const windows = [...Array(20)].map((_, k) => { const y = 2012 + Math.floor(k / 2), m = k % 2 ? 7 : 1;
    return [`${y}-${String(m).padStart(2, "0")}-01`, `${y + 4}-${String(m === 1 ? 12 : 6).padStart(2, "0")}-${m === 1 ? 31 : 30}`]; });
  const dates = [...Array(51)].map((_, i) => iso(Date.UTC(2026, 0, 7) + i * 7 * D));
  const paid = dates.map((_, i) => 1000 + 100 * 2 * Math.floor(i / 2)), payday = paid.map((p, i) => p * (1 - 0.3 * Math.sin(i / 16)));
  const cdb = paid.map(p => p * 1.05), stretch = f => [...Array(20)].map(() => [...Array(48)].map((_, j) => 1000 * Math.exp(f * j / 48)));
  const leader = (front, i) => ({key: `${front}-${i}`, title: `Series ${i} low · Other ${i} rising`, in_btc: i % 2 === 0,
    rule: {buy_when: [`Series ${i} is in the lowest 20% of its last 4 years`, `Other ${i} rose over the last month`],
           sell_when: i === 2 ? [] : [`BTC's return over the last 6 months is in the highest 20% of its last 4 years`], hold: 100 + i, stop: i === 1 ? 0.2 : 0, tax_aware: i === 1},
    typical: 2 + i / 10, worst: i === 3 ? -0.05 : 1, worst_from: "2021-07-01", worst_to: "2025-06-30", ahead: 20 - i,
    windows: [...Array(20)].map((_, k) => (k === 7 && i === 3) ? -0.05 : 1 + k / 20), fresh: 0.1 * i, fresh_value: payday.at(-1) * (1 + 0.1 * i),
    trades: 10 + i, in_market: 0.5, luck_typical: -0.4, luck_fresh: 0, beats_luck: i === 3 ? null : 1, luck_fresh_value: payday.at(-1), found_gen: 1,
    path: {fresh: payday.map((v, k) => v * (1 + 0.1 * i * k / 50)), stretches: stretch(1 + i / 4)},
    spells: front === "cycle" ? [[30, 400], [900, 1600], [n - 200, i % 2 === 0 ? null : n - 50]] : [...Array(60)].map((_, k) => [k * 90, k * 90 + 20]).concat(i % 2 === 0 ? [[n - 10, null]] : [])});
  const front = (key, name, about) => ({name, about, generation: 10, simulated: 1234567, began: "2026-12-21T21:50:59", improved: "2026-12-22T02:08:30", judged: 5,
    windows, fresh_from: "2026-01-01", fresh_paid: paid.at(-1), fresh_payday: payday.at(-1), leaders: [1, 2, 3].map(i => leader(key, i))});
  const fronts = {cycle: front("cycle", "Cycles", "long"), short: front("short", "2–4 week trades", "short"),
    btc: front("btc", "BTC's own signals", "btc")};
  const paper = [{key: "cycle-1", front: "cycle", since: "2026-12-21", in_btc: false, value: 5100, payday: 5000, title: "x", rule: fronts.cycle.leaders[0].rule},
    {key: "p-2", front: "short", since: "2026-12-21", in_btc: true, value: 4900, payday: 5000, title: "Series 9 high", rule: fronts.short.leaders[1].rule},
    {key: "p-3", front: "short", since: "2026-12-22", in_btc: true, value: null, payday: null, title: "Series 8 high", rule: fronts.short.leaders[2].rule}];
  return {asof: "2026-12-20", built: "2026-12-22 07:16", pile: 1000, pay: 100, years: 4, fronts, paper, btc: {start: "2012-01-01", brl},
    path: {fresh: {dates, paid, payday, cdb}, stretches: {months: 48, paid: stretch(0.5), payday: stretch(1), cdb: stretch(0.3)}}};
}

async function page(fetchOk = true) {
  const w = new Window({url: "http://localhost/", width: 1300, height: 900, settings: {enableJavaScriptEvaluation: true, suppressInsecureJavaScriptEnvironmentWarning: true}});
  const errs = [];
  w.console.error = (...a) => errs.push(a.join(" "));
  w.addEventListener("error", e => errs.push(e.message));
  w.fetch = async () => fetchOk ? {ok: true, json: async () => fixture()} : {ok: false, status: 404};
  w.document.write(html);
  await new Promise(r => setTimeout(r, 60));
  return {w, d: w.document, errs};
}

const fails = [];
const check = (ok, what) => { if (!ok) fails.push(what); };
const {w, d, errs} = await page();
const wait = () => new Promise(r => setTimeout(r, 20)), click = el => el.dispatchEvent(new w.MouseEvent("click", {bubbles: true}));
const clean = () => !/undefined|NaN/.test(d.body.textContent) && !/undefined|NaN/.test(d.getElementById("btc").innerHTML);

check(["Hold BTC", "Stay out of BTC", "Split"].includes(d.querySelector(".call b")?.textContent), "today's call");
check(d.querySelectorAll(".card").length === 3, "three cards");
check(d.querySelector(".sel h2").textContent === "Long hold #1: Series 1 low · Other 1 rising", "first strategy selected, titled from the data");
check(d.querySelectorAll("#btc rect.held").length === 3 && d.querySelectorAll("#money path").length === 5, "both charts drawn");
check(clean(), "no undefined/NaN on load");
check(d.querySelectorAll("[data-kind]").length === 3, "three kinds offered");
check(/long holds, .* short trades and .* holds on BTC's own signals are in BTC today/.test(d.querySelector(".lede").textContent), "lede counts every kind");
for (let i = 0; i < 3; i++) {
  click(d.querySelectorAll(".card")[i]); await wait();
  check(d.querySelector(".sel h2").textContent.startsWith(`Long hold #${i + 1}:`), `card ${i + 1} selects`);
  check(d.querySelectorAll('.card[aria-pressed="true"]').length === 1, `card ${i + 1} alone pressed`);
  check(clean(), `card ${i + 1} clean`);
}
const before = d.getElementById("s-rule").outerHTML;
click(d.querySelector('[data-range="y1"]')); await wait();
check(d.querySelector('[data-range="y1"]').getAttribute("aria-pressed") === "true" && d.querySelector('[data-range="y1"]').textContent === "2026", "range 2026 pressed, labelled from fresh_from");
check(d.getElementById("s-rule").outerHTML === before, "a range click leaves the rest of the page alone");
check(d.querySelectorAll("#btc .buy, #btc .sell").length > 0, "zoomed in, buys and sells are marked");
click(d.querySelector('[data-kind="short"]')); await wait();
check(d.querySelector(".sel h2").textContent.startsWith("Short trade #1:"), "kind switch selects the short #1");
click(d.querySelector('[data-kind="btc"]')); await wait();
check(d.querySelector(".sel h2").textContent.startsWith("BTC-signal hold #1:") && /watch only BTC itself/.test(d.getElementById("s-kind").textContent), "BTC-signal kind selects its #1 and says what it watches");
check(clean(), "BTC-signal kind clean");
click(d.querySelector('[data-kind="short"]')); await wait();
click(d.querySelector('[data-range="all"]')); await wait();
check(d.querySelectorAll("#btc .buy").length === 0 && /zoom in/.test(d.getElementById("key").textContent), "dense trades: markers hidden, key says zoom in");
click(d.querySelector('[data-act="paper"]')); await wait();
const rows = [...d.querySelectorAll(".prow")];
check(rows.length === 3 && rows[0].textContent.startsWith("Long hold #1") && /starts tomorrow/.test(rows.at(-1).textContent), "paper list: sorted, leader named by rank, not-yet-traded row");
check(clean(), "clean after every control");
check(!errs.length, "no script errors: " + errs.join("; "));
const bad = await page(false);
check(/did not load/.test(bad.d.getElementById("app").textContent), "failed fetch says so");

if (fails.length) { console.error("FAILED:\n- " + fails.join("\n- ")); process.exit(1); }
console.log("page test: all checks passed");
process.exit(0);
