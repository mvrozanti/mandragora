const $ = (id) => document.getElementById(id);
const when = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });

function problem(text) {
  $("problem").textContent = text || "";
  $("problem").hidden = !text;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

async function api(path, method) {
  const answer = await fetch("/api/messages" + path, { method: method || "GET", redirect: "manual" });
  if (answer.type === "opaqueredirect" || answer.status === 401) {
    location.reload();
    throw new Error("your login expired");
  }
  if (!answer.ok) throw new Error("the server answered " + answer.status);
  return answer.json();
}

function button(label, act) {
  const node = el("button", "mv-btn", label);
  node.type = "button";
  node.onclick = async () => {
    problem();
    try {
      await act(node);
    } catch (error) {
      problem("That didn't work: " + error.message + ".");
    }
  };
  return node;
}

function deleteButton(m) {
  return button("Delete", async (node) => {
    if (!node.classList.contains("is-sure")) {
      node.classList.add("is-sure");
      node.textContent = "Delete for good";
      setTimeout(() => {
        node.classList.remove("is-sure");
        node.textContent = "Delete";
      }, 4000);
      return;
    }
    await api("/" + m.id, "DELETE");
    await load();
  });
}

function row(m) {
  const node = el("li", "letter-row" + (m.read_at ? "" : " is-unread"));
  const about = el("div", "stack");
  const time = el("h2", "letter-row__when", when.format(new Date(m.received_at)));
  about.append(time);
  about.append(
    el("p", "soft", m.openable
      ? `Message ${m.id}, ${m.size.toLocaleString()} bytes`
      : `Message ${m.id} can't be opened with your current key. It was encrypted to ${m.recipients.join(", ") || "an unknown key"}.`),
  );
  const actions = el("div", "actions");
  if (m.openable) actions.append(button("Copy", async (b) => copyInto(b, (await api("/" + m.id)).armored)));
  if (!m.read_at) actions.append(button("Mark read", async () => { await api(`/${m.id}/read`, "POST"); await load(); }));
  actions.append(deleteButton(m));
  node.append(about, actions);
  return node;
}

async function load() {
  const list = await api("");
  const unread = list.filter((m) => !m.read_at).length;
  $("title").textContent = unread ? `Inbox, ${unread} unread` : "Inbox";
  $("messages").replaceChildren(...(list.length ? list.map(row) : [el("li", "nothing", "Nothing here yet. Messages sent from the public page appear here.")]));
  $("messages").removeAttribute("aria-busy");
}

const reload = () => load().then(() => problem(), (error) => problem("The messages didn't load: " + error.message + "."));
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && reload());
reload();
