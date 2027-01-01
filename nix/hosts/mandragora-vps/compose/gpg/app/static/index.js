const $ = (id) => document.getElementById(id);
const key = openpgp.readKey({ armoredKey: $("pubkey").textContent });
const day = new Intl.DateTimeFormat(undefined, { dateStyle: "long", timeStyle: "short" });
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const idle = $("hint").textContent;

function show(tab) {
  for (const link of document.querySelectorAll(".mv-tabs__tab")) {
    if (link.hash === "#" + tab) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  for (const panel of document.querySelectorAll("[data-tab]")) panel.hidden = panel.dataset.tab !== tab;
  $("sent").hidden = true;
}
const route = () => show(location.hash === "#check" ? "check" : "write");
addEventListener("hashchange", route);
route();

function hint(text, kind) {
  $("hint").textContent = text;
  $("hint").className = kind || "soft";
}

const letter = () => pgpPage.compose({ message: $("message").value, name: $("name").value, reply: $("reply").value });

function showRoom() {
  const left = pgpPage.limit - pgpPage.size(letter());
  $("send").disabled = left < 0;
  if (left < 0) hint(`Too long. Shorten it by about ${(-left).toLocaleString()} characters.`, "warn");
  else if (left < 5000) hint(`Room for about ${left.toLocaleString()} more characters.`);
  else hint(idle);
}
for (const id of ["message", "name", "reply"]) $(id).addEventListener("input", showRoom);

async function seal(box, sealed) {
  const plain = box.value;
  box.readOnly = true;
  box.classList.add("is-sealing");
  const began = performance.now();
  for (let done = calm.matches ? 1 : 0; done < 1; ) {
    await new Promise(requestAnimationFrame);
    done = Math.min(1, (performance.now() - began) / 650);
    const turned = Math.ceil(plain.length * done);
    box.value = sealed.slice(0, turned) + plain.slice(turned);
  }
  return () => {
    box.value = plain;
    box.readOnly = false;
    box.classList.remove("is-sealing");
  };
}

$("write-form").onsubmit = async (event) => {
  event.preventDefault();
  const box = $("message");
  if (!box.value.trim()) return hint("Write a message first.", "warn");
  $("send").disabled = true;
  let restore = () => {};
  try {
    const sealed = await pgpPage.seal(await key, letter());
    restore = await seal(box, sealed);
    hint("Sending…");
    const answer = await fetch("/inbox", { method: "POST", headers: { "Content-Type": "text/plain" }, body: sealed });
    restore();
    if (!answer.ok) {
      const { detail } = await answer.json().catch(() => ({}));
      throw new Error(detail || "the server answered " + answer.status);
    }
    $("sealed").textContent = sealed;
    $("write-form").reset();
    hint(idle);
    $("write-form").hidden = true;
    $("sent").hidden = false;
    $("sent-title").focus();
  } catch (error) {
    restore();
    hint(`Not sent: ${error.message}. Your message is still here.`, "bad");
  } finally {
    $("send").disabled = false;
  }
};

$("again").onclick = () => {
  show("write");
  $("message").focus();
};

function verdict(kind, title, why, text) {
  $("verdict").className = "verdict " + kind;
  $("verdict-title").textContent = title;
  $("verdict-why").textContent = why;
  $("signed-text").textContent = text || "";
  $("signed-text").hidden = !text;
  $("verdict").hidden = false;
  $("verdict").scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
}
$("signed").addEventListener("input", () => ($("verdict").hidden = true));

$("check-form").onsubmit = async (event) => {
  event.preventDefault();
  let found;
  try {
    found = await pgpPage.check(await key, $("signed").value);
  } catch {
    return verdict("bad", "This can't be read", "Part of the signed message is missing or damaged. Paste it again, from the first line to the last.");
  }
  if (found.state === "valid") return verdict("ok", "I signed this", `Signed ${day.format(found.when)}. The signature covers exactly this text:`, found.text);
  if (found.state === "other") return verdict("bad", "Not signed with this key", `The signature was made with a different key, ${found.keyId}.`);
  if (found.state === "invalid") return verdict("bad", "The signature doesn't match", "The text was changed after I signed it, or the signature is forged.");
  verdict("", "No signed message here", "Paste all of it, including the BEGIN and END lines.");
};
