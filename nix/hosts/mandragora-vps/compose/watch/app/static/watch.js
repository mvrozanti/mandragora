(function () {
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (v) {
    return String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  };

  var state = {
    filter: "all",
    open: null,
    watchers: [],
    kinds: {},
    health: null,
    triggers: {},
    adding: null,
    composing: false,
    stopAfter: 0,
    busy: false
  };

  var api = function (method, path, body) {
    var opts = { method: method, credentials: "same-origin", cache: "no-store" };
    if (body !== undefined) {
      opts.headers = { "Content-Type": "application/json" };
      opts.body = JSON.stringify(body);
    }
    return fetch(path, opts).then(function (r) {
      if (!r.ok) return r.text().then(function (t) {
        var said = t;
        try { said = JSON.parse(t).detail || t; } catch (e) { said = t; }
        throw new Error(said || r.status);
      });
      return r.status === 204 ? null : r.json();
    });
  };

  var toastTimer = null;
  var toast = function (msg, isError) {
    var el = $("toast");
    el.textContent = msg;
    el.className = "wa-toast" + (isError ? " err" : "");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, isError ? 6000 : 2600);
  };

  var ago = function (iso) {
    if (!iso) return "never";
    var mins = (Date.now() - Date.parse(iso)) / 60000;
    if (!isFinite(mins)) return "?";
    if (mins < 1) return "just now";
    if (mins < 60) return Math.round(mins) + "m ago";
    if (mins < 1440) return Math.round(mins / 60) + "h ago";
    return Math.round(mins / 1440) + "d ago";
  };
  var until = function (iso) {
    var mins = (Date.parse(iso) - Date.now()) / 60000;
    if (!isFinite(mins) || mins <= 0) return "shortly";
    if (mins < 60) return "in " + Math.round(mins) + "m";
    return "in " + Math.round(mins / 60) + "h";
  };

  var backingOff = function (w) {
    return w.retry_after && Date.parse(w.retry_after) > Date.now();
  };

  // A redraw must not take away what is being typed: same markup is left alone, and otherwise
  // edited fields and the cursor are put back.
  var paint = function (el, html) {
    if (el.painted === html) return;
    var edited = {};
    var active = document.activeElement;
    var focus = active && active.id && el.contains(active) ? { id: active.id, at: active.selectionStart } : null;
    el.querySelectorAll("input[id], select[id]").forEach(function (f) {
      if (f.type === "checkbox") { if (f.checked !== f.defaultChecked) edited[f.id] = f.checked; }
      else if (f.tagName === "SELECT" ? f.selectedIndex > 0 : f.value !== f.defaultValue) edited[f.id] = f.value;
    });
    el.innerHTML = html;
    el.painted = html;
    Object.keys(edited).forEach(function (id) {
      var f = $(id);
      if (!f) return;
      if (f.type === "checkbox") f.checked = edited[id]; else f.value = edited[id];
    });
    var back = focus && $(focus.id);
    if (back) {
      back.focus();
      if (focus.at != null && back.setSelectionRange) back.setSelectionRange(focus.at, focus.at);
    }
  };

  // The server keeps one row per place it looks; a watch is every place that shares a watch_id.
  var sum = function (list, field) { return list.reduce(function (n, w) { return n + (w[field] || 0); }, 0); };
  var asWatch = function (key, places) {
    var some = function (field) { return places.some(function (w) { return w[field]; }); };
    var first = places[0];
    var live = places.filter(function (w) { return w.push && (w.enabled || w.finished); });
    var g = {
      key: key, places: places, watchId: first.watch_id,
      name: first.condition || first.name || (first.kind + ":" + first.target),
      enabled: some("enabled"), push: some("push"), nags: some("requires_ack"),
      failing: some("last_error"), once: some("stop_after"),
      finished: some("finished") && !some("enabled"),
      open: sum(places, "open_trigger_count"), fired: sum(places, "trigger_count"),
      needs: sum(live, "open_trigger_count")
    };
    g.state = !g.enabled && !g.finished ? "paused" : !g.push ? "feed" : g.needs ? "triggered" : g.finished ? "done" : "waiting";
    return g;
  };
  var watches = function () {
    var order = [];
    var byKey = {};
    state.watchers.forEach(function (w) {
      var key = w.watch_id != null ? "watch-" + w.watch_id : "watcher-" + w.id;
      if (!byKey[key]) { byKey[key] = []; order.push(key); }
      byKey[key].push(w);
    });
    var rank = { triggered: 0, waiting: 1, done: 2, feed: 3, paused: 4 };
    return order.map(function (key) { return asWatch(key, byKey[key]); })
      .sort(function (a, b) { return rank[a.state] - rank[b.state]; });
  };

  var chips = function (g) {
    var out = [];
    var waits = g.places.filter(backingOff)[0];
    if (g.failing) out.push('<span class="mv-pill is-down">failing</span>');
    if (waits) out.push('<span class="mv-pill is-warn">retrying ' + until(waits.retry_after) + "</span>");
    if (g.push) out.push('<span class="mv-pill">' + (g.once ? "once" : "repeat") + "</span>");
    if (g.nags) out.push('<span class="mv-pill is-warn">' + (g.places[0].kind === SIREN ? "siren" : "nags hourly") + "</span>");
    if (g.places.some(function (w) { return w.ai_spec; })) out.push('<span class="mv-pill is-down" title="set by the retired ai judge; nothing from this place is sent until you save its rule again">muted by old spec</span>');
    return out.join("");
  };

  var stateDot = function (g) {
    if (g.failing) return "is-down";
    if (g.state === "triggered") return "is-ok";
    return g.state === "waiting" ? "is-warn" : "is-unknown";
  };
  var stateWord = function (g) { return g.state === "triggered" ? g.needs + " to review" : g.state; };

  var FILTERS = [
    { id: "all", label: "all" },
    { id: "triggered", label: "triggered" },
    { id: "waiting", label: "waiting" },
    { id: "done", label: "done" },
    { id: "feed", label: "feeds" },
    { id: "paused", label: "paused" }
  ];

  var matching = function () {
    return watches().filter(function (g) { return state.filter === "all" || g.state === state.filter; });
  };

  var renderAlerts = function () {
    var out = [];
    var h = state.health;
    if (h) {
      Object.keys(h.tasks || {}).forEach(function (name) {
        var st = h.tasks[name];
        if (st === "alive" || st === "disabled") return;
        if (st === "sweep-only") {
          out.push('<div class="wa-alert"><b>judge model loop is off</b> — spec\u2019d events are dismissed by their literal gate, and anything it cannot dismiss is escalated unjudged after ' +
            (h.judge_deadline_hours || 24) + "h</div>");
          return;
        }
        out.push('<div class="wa-alert is-down"><b>' + name + " is not running</b> — restart it; unjudged events escalate after " +
          (h.judge_deadline_hours || 24) + "h rather than waiting forever</div>");
      });
      if ((h.escalated_open || 0) > 0) {
        out.push('<div class="wa-alert"><b>' + h.escalated_open + " event" + (h.escalated_open > 1 ? "s" : "") +
          " escalated unjudged</b> — pushed without a model verdict, judge them yourself</div>");
      }
      if (!h.inbox_enabled) out.push('<div class="wa-alert"><b>the phone inbox is not configured</b> — nothing can notify you</div>');
    }
    var broken = watches().filter(function (g) { return g.failing; });
    if (broken.length) {
      out.push('<div class="wa-alert"><b>' + broken.length + " watch" + (broken.length > 1 ? "es are" : " is") +
        " failing</b> — " + esc(broken.map(function (g) { return g.name; }).slice(0, 3).join(", ")) +
        (broken.length > 3 ? " and " + (broken.length - 3) + " more" : "") + "</div>");
    }
    paint($("alerts"), out.join(""));
  };

  var renderFilters = function () {
    var all = watches();
    paint($("filters"), FILTERS.map(function (f) {
      var n = f.id === "all" ? all.length : all.filter(function (g) { return g.state === f.id; }).length;
      return '<button class="wa-filter" role="tab" data-act="filter" data-arg="' + f.id +
        '" aria-selected="' + (state.filter === f.id) + '">' + f.label + '<span class="n">' + n + "</span></button>";
    }).join(""));
  };

  var triggerHTML = function (t) {
    return '<div class="wa-trig' + (t.acked_at ? " is-accepted" : "") + '">' +
      '<a class="wa-trig__title" href="' + esc(t.link || "#") + '" target="_blank" rel="noopener">' + esc(t.title) + "</a>" +
      (t.tags ? '<div class="wa-trig__tags">' + t.tags.split(/\s+/).filter(Boolean).map(function (tag) {
        return '<span class="mv-pill">' + esc(tag.replace(/^vuln:/, "").replace(/_/g, "-")) + "</span>";
      }).join("") + "</div>" : "") +
      '<div class="wa-trig__meta"><span>' + ago(t.received_at) + "</span>" +
      (t.escalated_at && t.ai_verdict !== "GO" ? "<span>\u26aa unjudged</span>" : "") +
      (t.acked_at ? "<span>accepted</span>" : "") + "</div>" +
      (t.ai_reason ? '<div class="wa-trig__reason">' + esc(t.ai_reason) + "</div>" : "") +
      (t.acked_at ? "" : '<div class="wa-acts"><button class="wa-btn primary" data-act="accept" data-arg="' +
        t.id + '">accept</button></div>') + "</div>";
  };

  var modeHTML = function (act, arg, once) {
    var side = function (value, word) {
      return '<button class="wa-seg__side" type="button" data-act="' + act + '" data-arg="' + arg + '" data-value="' + value +
        '" aria-pressed="' + (once === (value === 1)) + '">' + word + "</button>";
    };
    return '<div class="wa-mode"><div class="wa-seg" role="group" aria-label="once or repeat">' + side(1, "once") + side(0, "repeat") +
      '</div><span class="wa-hint">' + (once ? "one message, then it stops" : "a message every time it happens") + "</span></div>";
  };

  var SIREN = "nuclear_alarm";
  var SIREN_RULE = "sounds when two news outlets report a nuclear strike within 15 minutes, or on an official US missile or nuclear " +
    "attack warning. after you accept, headlines stay quiet for 6 hours.";

  var placeHTML = function (g, w) {
    var kind = state.kinds[w.kind] || {};
    return '<div class="wa-place">' +
      '<p class="wa-place__name">' + esc(w.kind) + " · " + esc(w.target) + "</p>" +
      (w.last_error ? '<p class="wa-err">' + esc(w.last_error) +
        (backingOff(w) ? " · backing off, retrying " + until(w.retry_after) : "") + "</p>" : "") +
      '<p class="wa-emits">' + (w.enabled ? "checked " + ago(w.last_polled_at) : w.finished ? "stopped after firing" : "paused") +
      (kind.emits ? " · gives us " + esc(kind.emits) : "") + "</p>" +
      (w.kind === SIREN ? '<p class="wa-emits">' + SIREN_RULE + "</p></div>" :
      '<div class="wa-field"><label for="rule-' + w.id + '">match rule</label>' +
      '<input class="wa-input" id="rule-' + w.id + '" value="' + esc(w.match_rule || "") +
      '" placeholder="blank and everything this source emits is sent"></div>' +
      '<div class="wa-acts"><button class="wa-btn" data-act="saverule" data-arg="' + w.id + '">save rule</button>' +
      (g.places.length > 1 && !g.finished ? '<button class="wa-btn" data-act="toggleplace" data-arg="' + w.id + '">' +
        (w.enabled ? "pause this place" : "resume this place") + "</button>" : "") +
      "</div></div>");
  };

  var panelHTML = function (g) {
    var loaded = state.triggers[g.key];
    var trig = !g.fired
      ? '<p class="mv-empty" style="padding:var(--mv-space-4) 0">nothing has fired yet</p>'
      : loaded
        ? loaded.map(triggerHTML).join("")
        : '<p class="mv-empty" style="padding:var(--mv-space-4) 0">loading</p>';
    var act = function (name, word, cls) {
      return '<button class="wa-btn' + (cls ? " " + cls : "") + '" data-act="' + name + '" data-arg="' + g.key + '">' + word + "</button>";
    };

    var siren = g.places[0].kind === SIREN;
    return '<div class="wa-panel">' +
      (g.push && !siren ? '<div><p class="wa-panel__label">tell me</p>' + modeHTML("mode", g.key, g.once) + "</div>" : "") +
      '<div class="wa-acts">' +
      (g.open ? act("acceptall", "accept all " + g.open, "primary") : "") +
      act("toggle", g.enabled ? "pause" : g.finished ? "watch again" : "resume", g.finished && !g.open ? "primary" : "") +
      act("poll", "check now") +
      (siren ? (g.enabled ? act("testalarm", "test the siren") : "") :
        act("push", g.push ? "stop notifying" : "notify me") +
        act("reqack", g.nags ? "stop nagging" : "nag hourly until accepted")) +
      act("del", "delete", "danger") + "</div>" +
      '<div><p class="wa-panel__label">what fired it</p>' + trig + "</div>" +
      '<div><p class="wa-panel__label">' + (g.places.length > 1 ? "looks in " + g.places.length + " places" : "looks in") + "</p>" +
      g.places.map(function (w) { return placeHTML(g, w); }).join("") +
      (siren ? "" : '<p class="wa-emits">A match rule is checked against the title, summary and tags. Words must all appear; AND, OR, NOT and ' +
      '(parentheses) combine them; "quoted phrases" match as a phrase.</p>') + "</div></div>";
  };

  var renderGrid = function () {
    var rows = matching();
    if (!rows.length) { paint($("grid"), '<p class="mv-empty">nothing here</p>'); return; }
    paint($("grid"), rows.map(function (g) {
      var open = state.open === g.key;
      var first = g.places[0];
      return '<article class="wa-tile' + (open ? " is-open" : "") + '">' +
        '<div class="wa-tile__head" role="button" tabindex="0" data-act="open" data-arg="' + g.key +
        '" aria-expanded="' + open + '">' +
        '<span class="mv-dot wa-tile__dot ' + stateDot(g) + '"></span>' +
        '<span><span class="wa-tile__name">' + esc(g.name) + "</span>" +
        '<span class="wa-tile__src">' + (g.places.length > 1 ? g.places.length + " places" : esc(first.kind) + " · " + esc(first.target)) + "</span>" +
        '<span class="wa-tile__chips">' + chips(g) + "</span></span>" +
        '<span class="wa-tile__state ' + g.state + '">' + stateWord(g) + "</span>" +
        "</div>" + (open ? panelHTML(g) : "") + "</article>";
    }).join(""));
  };

  var sayHTML = function () {
    return '<form class="wa-form" id="sayform">' +
      '<div class="wa-field wide"><label for="f-say">what are you waiting on?</label>' +
      '<input class="wa-input" id="f-say" autocomplete="off" placeholder="a battlefield game becomes playable on linux"' +
      (state.composing ? " readonly" : "") + ">" +
      '<div class="wa-hint">say the condition. where to look is worked out for you.</div></div>' +
      '<div class="wide">' + modeHTML("newmode", "", state.stopAfter > 0) + "</div>" +
      '<div class="wa-acts wide"><button class="wa-btn primary" type="submit"' + (state.composing ? " disabled" : "") + ">" +
      (state.composing ? "working, up to a minute" : "watch it") + "</button>" +
      '<button class="wa-btn" type="button" data-act="add" data-arg="hand">pick the source myself</button>' +
      '<button class="wa-btn" type="button" data-act="add">cancel</button></div></form>';
  };

  var handHTML = function () {
    var opts = Object.keys(state.kinds).map(function (k) {
      return '<option value="' + k + '">' + esc(state.kinds[k].label) + "</option>";
    }).join("");
    return '<form class="wa-form" id="addform">' +
      '<div class="wa-field"><label for="f-kind">source</label><select class="wa-select" id="f-kind">' + opts + "</select></div>" +
      '<div class="wa-field"><label for="f-target">target</label><input class="wa-input" id="f-target" placeholder="owner/repo, @handle, search terms…"></div>' +
      '<div class="wa-field wide"><label for="f-name">what are you waiting for</label><input class="wa-input" id="f-name" placeholder="e.g. severance s3 gets a date"></div>' +
      '<div class="wa-field wide"><label for="f-rule">match rule</label>' +
      '<input class="wa-input" id="f-rule" placeholder="e.g. jailbreak OR &quot;root exploit&quot; — blank and everything is sent"></div>' +
      '<div class="wide">' + modeHTML("newmode", "", state.stopAfter > 0) + "</div>" +
      '<div class="wa-checks wide"><label><input type="checkbox" id="f-push" checked> notify me on the phone when it fires</label>' +
      '<label><input type="checkbox" id="f-ack"> keep nagging hourly until I accept it <span class="wa-hint">— urgent security only</span></label></div>' +
      '<div class="wa-acts wide"><button class="wa-btn primary" type="submit">watch it</button>' +
      '<button class="wa-btn" type="button" data-act="add">cancel</button></div></form>';
  };

  var renderAdd = function () {
    paint($("add"), state.adding === "say" ? sayHTML() : state.adding === "hand" ? handHTML()
      : '<div class="wa-acts" style="margin-bottom:var(--mv-space-3)">' +
        '<button class="wa-btn primary" data-act="add" data-arg="say">watch something</button></div>');
  };

  var render = function () {
    renderAlerts();
    renderFilters();
    renderAdd();
    renderGrid();
    $("count").textContent = watches().length + " watches";
  };

  var loadTriggers = function (key) {
    var g = find(key);
    if (!g) return;
    return Promise.all(g.places.map(function (w) {
      return api("GET", "/api/watchers/" + w.id + "/triggers?limit=50");
    })).then(function (lists) {
      state.triggers[key] = [].concat.apply([], lists).sort(function (a, b) { return b.id - a.id; });
      render();
    }).catch(function (err) { toast("could not load what fired: " + err.message, true); });
  };

  var loadAll = function () {
    return Promise.all([
      api("GET", "/api/watchers"),
      api("GET", "/api/kinds"),
      api("GET", "/healthz").catch(function () { return null; })
    ]).then(function (res) {
      state.watchers = res[0];
      state.kinds = res[1];
      state.health = res[2];
      render();
      if (state.open != null) loadTriggers(state.open);
    }).catch(function (err) {
      toast("could not load: " + err.message, true);
    });
  };

  var withBusy = function (promise, okMsg) {
    if (state.busy) return;
    state.busy = true;
    return promise
      .then(function () { if (okMsg) toast(okMsg); state.triggers = {}; return loadAll(); })
      .catch(function (err) { toast(err.message || "failed", true); })
      .then(function () { state.busy = false; });
  };

  var find = function (key) {
    return watches().filter(function (g) { return g.key === key; })[0];
  };
  var each = function (places, call) {
    return places.reduce(function (done, w) { return done.then(function () { return call(w); }); }, Promise.resolve());
  };
  var patchAll = function (key, body) {
    return each(find(key).places, function (w) { return api("PATCH", "/api/watchers/" + w.id, body); });
  };

  var ACTS = {
    filter: function (arg) { state.filter = arg; render(); },
    open: function (arg) {
      state.open = state.open === arg ? null : arg;
      render();
      if (state.open != null && !state.triggers[state.open]) loadTriggers(state.open);
    },
    add: function (arg) { if (!state.composing) { state.adding = arg || null; render(); } },
    newmode: function (arg, value) { state.stopAfter = +value; render(); },
    mode: function (arg, value) {
      withBusy(api("PATCH", "/api/watchers/" + find(arg).places[0].id, { stop_after: +value }),
        +value ? "once: it stops after the next one" : "repeat: every time it happens");
    },
    accept: function (arg) { withBusy(api("POST", "/api/events/" + arg + "/ack"), "accepted"); },
    acceptall: function (arg) {
      withBusy(each(find(arg).places, function (w) { return api("POST", "/api/watchers/" + w.id + "/ack-all"); }), "all accepted");
    },
    poll: function (arg) {
      withBusy(each(find(arg).places, function (w) { return api("POST", "/api/watchers/" + w.id + "/poll"); }), "checked");
    },
    testalarm: function () {
      if (!window.confirm("sound the siren on the desktop and the phone now? it stops when you accept it, or after 2 minutes")) return;
      withBusy(api("POST", "/api/alarm/test"), "test alarm sent");
    },
    toggle: function (arg) {
      var g = find(arg);
      withBusy(each(g.places.filter(function (w) { return w.enabled === g.enabled; }), function (w) {
        return api("POST", "/api/watchers/" + w.id + "/toggle");
      }), g.enabled ? "paused" : "watching again");
    },
    toggleplace: function (arg) { withBusy(api("POST", "/api/watchers/" + arg + "/toggle")); },
    push: function (arg) { withBusy(patchAll(arg, { push: !find(arg).push })); },
    reqack: function (arg) { withBusy(patchAll(arg, { requires_ack: !find(arg).nags, reminder_interval: 3600 })); },
    saverule: function (arg) {
      withBusy(api("PATCH", "/api/watchers/" + arg, { match_rule: $("rule-" + arg).value.trim(), ai_spec: null }), "saved");
    },
    del: function (arg) {
      var g = find(arg);
      if (!window.confirm("stop watching \"" + g.name + "\" and drop everything it caught?")) return;
      state.open = null;
      withBusy(api("DELETE", g.watchId != null ? "/api/watches/" + g.watchId : "/api/watchers/" + g.places[0].id), "deleted");
    }
  };

  var fire = function (el) {
    var fn = ACTS[el.dataset.act];
    if (fn) fn(el.dataset.arg, el.dataset.value);
  };

  document.addEventListener("click", function (ev) {
    var el = ev.target.closest("[data-act]");
    if (!el) return;
    if (ev.target.closest("a")) return;
    var sel = window.getSelection();
    if (el.dataset.act === "open" && sel && !sel.isCollapsed) return;
    ev.preventDefault();
    fire(el);
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    var el = ev.target.closest('[role="button"][data-act]');
    if (!el) return;
    ev.preventDefault();
    fire(el);
  });

  document.addEventListener("submit", function (ev) {
    if (ev.target.id === "sayform") {
      ev.preventDefault();
      var said = $("f-say").value.trim();
      if (state.composing) return;
      if (!said) { toast("say what you want to know", true); return; }
      state.composing = true;
      render();
      api("POST", "/api/compose/quick", { text: said, stop_after: state.stopAfter }).then(function (res) {
        state.composing = false;
        state.adding = null;
        toast("watching" + (res.stop_after ? ", once" : ", repeat") + ": " + said);
        return loadAll();
      }).catch(function (e) {
        state.composing = false;
        render();
        toast(String(e && e.message ? e.message : e), true);
      });
      return;
    }
    if (ev.target.id !== "addform") return;
    ev.preventDefault();
    var payload = {
      kind: $("f-kind").value,
      target: $("f-target").value.trim(),
      name: $("f-name").value.trim(),
      match_rule: $("f-rule").value.trim() || null,
      requires_ack: $("f-ack").checked,
      push: $("f-push").checked,
      stop_after: state.stopAfter
    };
    if (payload.requires_ack) payload.reminder_interval = 3600;
    if (!payload.target) { toast("target is required", true); return; }
    withBusy(api("POST", "/api/watchers", payload).then(function () { state.adding = null; }), "watching");
  });

  loadAll();
  setInterval(function () {
    if (document.visibilityState === "visible" && !state.busy) loadAll();
  }, 60000);
})();
