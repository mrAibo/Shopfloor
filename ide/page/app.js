"use strict";
// Страница окна IDE. Обмен с сервером — docs/ide/protocol.md. Текст модели и проекта — только через textContent.
(() => {
  const T = window.STRINGS;
  const FEED_KEPT = 1000;
  const token = new URLSearchParams(location.search).get("t") || "";
  const $ = (id) => document.getElementById(id);
  const cards = new Map();
  let boot = "", seen = 0, state = null, timer = 0;
  // лента внизу: новые строки прокручивают её, пока человек не ушёл выше
  let follow = true;
  // по чему нарисована таблица плана
  let drawn = "";
  const LIMITS = ["runs", "minutes", "tokens", "usd", "hours"], WHOLE = ["runs", "tokens"];
  // поле предела по имени
  const limits = {};

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function show(node, text) {
    node.hidden = !text;
    node.textContent = text || "";
  }

  const url = (path) => path + "?t=" + encodeURIComponent(token);

  // → "" или причина словами
  async function post(path, body) {
    try {
      const r = await fetch(url(path), {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      const reply = await r.json();
      return reply.ok ? "" : T.errors[reply.error] || reply.error;
    } catch {
      return T.notSent;
    }
  }

  // ── черновики: переживают перезагрузку вкладки и остановку ──
  // Ключ — сам вопрос: после «Продолжить» он приходит карточкой с новым номером. Стирает черновик только отправка.

  const draftKey = (data) => "sf-ide:" + boot + ":" + JSON.stringify([data.type, data.question, data.options]);

  function draft(data, value) {
    try {
      if (value === undefined) return JSON.parse(localStorage.getItem(draftKey(data))) || {};
      if (value === null) localStorage.removeItem(draftKey(data));
      else localStorage.setItem(draftKey(data), JSON.stringify(value));
    } catch { /* хранилище выключено: ответить можно и без черновика */ }
    return {};
  }

  function dropOldDrafts() {
    try {
      for (const key of Object.keys(localStorage)) {
        if (key.startsWith("sf-ide:") && !key.startsWith("sf-ide:" + boot + ":")) localStorage.removeItem(key);
      }
    } catch { /* то же */ }
  }

  // ── карточки ──

  function drawCard(data) {
    const node = el("article", "card");
    const title = el("h2", "", data.question);
    title.id = "card-" + data.card;
    node.setAttribute("aria-labelledby", title.id);
    if (data.header) node.append(el("p", "quiet", data.header));
    node.append(title);
    if (data.context.length) {
      const box = el("div", "context");
      box.append(el("p", "quiet", T.context), el("pre", "", data.context.join("\n")));
      node.append(box);
    }
    (data.docs || []).forEach((doc, index) => {
      const box = el("details", "doc");
      box.open = doc.open || index === 0;
      box.append(el("summary", "", doc.title), el("pre", "", doc.text));
      node.append(box);
    });
    const error = el("p", "error");
    error.setAttribute("role", "alert");
    const send = async (value) => {
      const controls = [...node.querySelectorAll("button, input, textarea")];
      const off = controls.map((c) => c.disabled);
      const kept = draft(data);
      // до отправки: тот же вопрос может прийти снова раньше ответа сервера
      draft(data, null);
      controls.forEach((c) => { c.disabled = true; });
      error.textContent = await post("/api/answer", { card: data.card, value });
      if (!error.textContent) return;
      draft(data, kept);
      controls.forEach((c, i) => { c.disabled = off[i]; });
    };
    const draw = { ask: drawChoices, approve: drawApprove }[data.type] || drawForm;
    node.append(draw(data, send), error);
    return node;
  }

  function drawChoices(data, send) {
    const row = el("div", "choices");
    for (const option of data.options) {
      const button = el("button", "", option.label);
      button.type = "button";
      button.addEventListener("click", () => send(option.label));
      row.append(button);
    }
    return row;
  }

  function sendOnEnter(words, form, button) {
    words.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        form.requestSubmit(button);
      }
    });
  }

  // утвердить кнопкой или вернуть с замечанием; начатое замечание утверждение закрывает, чтобы не потеряться
  function drawApprove(data, send) {
    const form = el("form");
    const label = el("label", "own", T.remark);
    const words = el("textarea");
    words.rows = 3;
    words.value = draft(data).text || "";
    label.append(words);
    const row = el("div", "choices");
    const agree = data.options.map((option) => {
      const button = el("button", "main", option.label);
      button.type = "button";
      button.addEventListener("click", () => send(option.label));
      return button;
    });
    const back = el("button", "", T.sendBack);
    back.type = "submit";
    const changed = () => {
      back.disabled = !words.value.trim();
      agree.forEach((button) => { button.disabled = !back.disabled; });
    };
    words.addEventListener("input", () => {
      draft(data, { text: words.value });
      changed();
    });
    sendOnEnter(words, form, back);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!back.disabled) send(words.value);
    });
    changed();
    row.append(...agree, back);
    form.append(label, el("p", "quiet", T.sendHint), row);
    return form;
  }

  function drawForm(data, send) {
    const form = el("form");
    const saved = draft(data);
    const picks = [];
    if (data.options.length) {
      const group = el("fieldset");
      group.setAttribute("aria-labelledby", "card-" + data.card);
      if (data.multi) group.append(el("p", "quiet", T.many));
      data.options.forEach((option, index) => {
        const line = el("label", "option");
        const input = el("input");
        input.type = data.multi ? "checkbox" : "radio";
        input.name = "card-" + data.card;
        input.checked = (saved.picked || []).includes(index);
        const words = el("span");
        words.append(el("strong", "", option.label));
        if (option.description) words.append(el("span", "quiet", option.description));
        line.append(input, words);
        group.append(line);
        picks.push(input);
      });
      form.append(group);
    }
    const label = el("label", "own", picks.length ? T.ownAnswer : T.ownOnly);
    const words = el("textarea");
    words.rows = 2;
    words.value = saved.text || "";
    label.append(words);
    const button = el("button", "main", T.send);
    button.type = "submit";
    const value = () => {
      if (!picks.length) return words.value;
      const own = words.value.trim();
      const chosen = data.options.filter((_, i) => picks[i].checked).map((o) => o.label);
      return (own && !data.multi ? [own] : own ? [...chosen, own] : chosen).join(", ");
    };
    const changed = () => {
      draft(data, { text: words.value, picked: picks.flatMap((p, i) => (p.checked ? [i] : [])) });
      button.disabled = data.type === "choose" && !value();
    };
    words.addEventListener("input", () => {
      if (!data.multi && words.value.trim()) picks.forEach((p) => { p.checked = false; });
      changed();
    });
    picks.forEach((p) => p.addEventListener("change", () => {
      if (!data.multi) words.value = "";
      changed();
    }));
    sendOnEnter(words, form, button);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!button.disabled) send(value());
    });
    button.disabled = data.type === "choose" && !value();
    form.append(label, el("p", "quiet", (data.type === "text" ? T.emptyAllowed + " " : "") + T.sendHint), button);
    return form;
  }

  function putCard(data) {
    const node = drawCard(data);
    if (cards.has(data.card)) cards.get(data.card).replaceWith(node);
    else $("cards").append(node);
    cards.set(data.card, node);
    const field = node.querySelector("textarea");
    if (field && document.activeElement === document.body) field.focus();
  }

  // → вопрос снятой карточки строкой для ленты
  function dropCard(data) {
    const node = cards.get(data.card);
    if (!node) return "";
    node.remove();
    cards.delete(data.card);
    return node.querySelector("h2").textContent + "\n";
  }

  // ── лента ──

  function plain(text) {
    const found = /^(\w+): ([\s\S]*)$/.exec(text);
    return found && Object.hasOwn(T.tools, found[1]) ? T.tools[found[1]] + ": " + found[2] : text;
  }

  function addLine(cls, text, at) {
    const feed = $("feed");
    const line = el("li", cls);
    const time = el("time", "", new Date(at * 1000).toLocaleTimeString(T.locale));
    line.append(time, el("span", "", text));
    feed.append(line);
    if (feed.childElementCount > FEED_KEPT) feed.firstElementChild.remove();
    scrollFeed();
  }

  function scrollFeed() {
    if (follow) $("feed").scrollTop = $("feed").scrollHeight;
  }

  function take(event) {
    if (event.seq <= seen) return;
    seen = event.seq;
    const { kind, data, at } = event;
    if (kind === "say") addLine("say", data.text, at);
    else if (kind === "feed") addLine("feed", plain(data.text), at);
    else if (kind === "card") putCard(data);
    else if (kind === "answered") {
      const asked = dropCard(data);
      addLine("you", asked + (data.value === null ? T.dropped : T.you + " " + (data.value || T.emptyAnswer)), at);
    } else if (kind === "run" && data.state === "started") addLine("you", T.runStarted, at);
    drawTop();
    refreshSoon();
  }

  // ── состояние ──

  function refreshSoon() {
    if (!timer) timer = setTimeout(refresh, 250);
  }

  async function refresh() {
    timer = 0;
    try {
      const r = await fetch(url("/api/state"));
      if (!r.ok) throw new Error(r.status);
      state = await r.json();
    } catch {
      return false;
    }
    draw();
    return true;
  }

  function drawTop() {
    document.title = cards.size ? T.titleAsk : T.title;
    if (!state) return;
    show($("status"), state.stopping ? T.stopping : cards.size ? T.asking : state.running ? T.running : T.idle);
  }

  function draw() {
    drawTop();
    $("title").textContent = state.title || T.title;
    $("project").textContent = state.project;
    $("start").textContent = T.resumePlan;
    $("start").hidden = state.running || state.phase !== "planning";
    $("stop").hidden = !state.running;
    $("stop").disabled = state.stopping;
    drawFirst();
    drawOutcome();
    drawLanded();
    drawWaiting();
    drawTickets();
    drawLaunch();
    drawSpend();
    scrollFeed();
  }

  // первая проверка и поле задачи; когда всё в порядке и прогон идёт, их нет
  function drawFirst() {
    const task = state.phase === "task", checks = state.checks || [];
    $("first").hidden = !task && checks.every((x) => x.ok);
    $("checks").replaceChildren(...checks.map((x) => {
      const line = el("li", x.ok ? "ok" : "todo");
      line.append(el("strong", "", (x.ok ? T.checkOk : T.checkBad) + " " + x.name));
      if (x.todo) line.append(el("p", "", x.todo));
      return line;
    }));
    if (!state.checks) $("checks").append(el("li", "quiet", T.checking));
    $("repo").hidden = state.repo;
    $("repo").disabled = $("check").disabled = state.running;
    $("ask-plan").hidden = !task || state.running;
    if (!$("planners").querySelector("input")) {
      state.planners.forEach((name, index) => {
        const line = el("label", "option"), input = el("input");
        input.type = "radio";
        input.name = "planner";
        input.value = name;
        input.checked = index === 0;
        line.append(input, el("span", "", T.planners[name] || name));
        $("planners").append(line);
      });
    }
    $("plan").disabled = !$("task").value.trim();
    $("work").hidden = task;
    if (state.phase !== "task") saveTask(null);
  }

  // задача остаётся в поле, пока прогон не начат: отказ и перезагрузка её не стирают
  const taskKey = () => "sf-ide:" + boot + ":task";

  function saveTask(value) {
    try {
      if (value === undefined) return localStorage.getItem(taskKey()) || "";
      if (value === null) localStorage.removeItem(taskKey());
      else localStorage.setItem(taskKey(), value);
    } catch { /* хранилище выключено */ }
    return "";
  }

  function drawOutcome() {
    const last = state.last;
    show($("outcome"), !last ? "" : last.code === 0 ? T.done : last.code === 130 ? T.stopped
      : T.failed + (last.reason ? ": " + last.reason : ""));
    $("outcome").classList.toggle("bad", Boolean(last) && last.code === 1);
  }

  // экран итога: прогон сдан этим окном
  let shownLanded = "";
  function drawLanded() {
    const box = $("landed"), landed = state.landed, key = JSON.stringify(landed);
    box.hidden = !landed;
    // перерисовка закрывала бы раскрытый отчёт
    if (!landed || key === shownLanded) return;
    shownLanded = key;
    const caveats = el("ul", "bad");
    caveats.append(...landed.caveats.map(text => el("li", "", text)));
    box.replaceChildren(el("h2", "", landed.caveats.length ? T.landedWith : T.landed), el("p", "", landed.result),
      ...(landed.caveats.length ? [caveats] : []), el("p", "same-model", T.sameModel));
    if (!landed.report) return;
    const doc = el("details", "doc");
    doc.append(el("summary", "", T.report), el("pre", "", landed.report));
    box.append(doc);
  }

  function drawWaiting() {
    // на вопрос сессии этого окна отвечает карточка
    const own = state.phase === "planning" || state.waiting && state.waiting.here && state.running;
    const box = $("waiting"), waiting = own ? null : state.waiting;
    box.hidden = !waiting;
    if (!waiting) return;
    const kind = Object.hasOwn(T.waits, waiting.kind) ? T.waits[waiting.kind] : waiting.kind;
    box.replaceChildren(el("strong", "", T.waiting + " — " + kind));
    if (waiting.note) box.append(el("p", "", "«" + waiting.note + "»"));
    box.append(el("p", "path", T.projectIs + " " + state.project), el("p", "quiet", !waiting.here ? T.waitingWhere
      : waiting.kind === "plan" ? T.waitingPlan : T.waitingHere));
  }

  function actionButton(text, body) {
    const button = el("button", "", text);
    button.type = "button";
    button.disabled = state.running;
    button.addEventListener("click", () => act(body));
    return button;
  }

  const word = (words, key) => (Object.hasOwn(words, key) ? words[key] : key || "");

  function drawRow(x) {
    const row = el("tr", "ticket " + x.status);
    const task = el("th");
    task.scope = "row";
    task.append(el("span", "num", x.id), el("span", "name", x.title || ""),
      el("span", "badge", T.statuses[x.status] || x.status));
    if (x.why) task.append(el("p", "quiet", x.why));
    if (x.status === "failed") task.append(actionButton(T.returnTicket, { name: "return", ticket: x.id }));
    const does = el("td");
    const now = x.pending || x;
    if (x.status === "pending" && state.choices) {
      const pick = (values, value, words, label) => {
        const select = el("select");
        select.setAttribute("aria-label", label + " " + x.id);
        // нынешнее значение видно, даже если выбрать его заново нельзя
        for (const name of values.includes(value) ? values : [value, ...values]) {
          const option = el("option", "", word(words, name));
          option.value = name;
          option.disabled = !values.includes(name);
          select.append(option);
        }
        select.value = value;
        does.append(select);
        return select;
      };
      const model = pick(state.choices.models, now.model, T.models, T.model);
      const effort = pick(state.choices.efforts, now.effort, {}, T.effort);
      const change = async () => {
        await act({ name: "route", ticket: x.id, model: model.value, effort: effort.value });
        // при отказе список вернётся к тому, что есть
        drawn = "";
      };
      model.addEventListener("change", change);
      effort.addEventListener("change", change);
    } else if (now.model) does.append(el("span", "", word(T.models, now.model) + " · " + now.effort));
    if (x.pending) does.append(el("p", "waits", T.pendingChange));
    if (x.advised_model) does.append(el("p", "quiet", T.advised + " " + word(T.models, x.advised_model) + " · " + x.advised_effort));
    row.append(task, el("td", "", word(T.difficulties, x.difficulty)), does,
      el("td", "", x.reviewer ? word(T.models, x.reviewer) + " " + T.afterLanding : T.checkOnly), el("td", "", x.reason || ""));
    return row;
  }

  function drawTickets() {
    // только по изменению: перерисовка закрывала бы открытый список выбора
    const key = JSON.stringify([state.tickets, state.choices, state.running]);
    if (key !== drawn) {
      drawn = key;
      $("tickets").replaceChildren(...state.tickets.map(drawRow));
    }
    $("plan-table").hidden = !state.tickets.length;
    show($("problem"), state.problem || (state.tickets.length ? "" : T.noTasks));
    $("aside").hidden = !state.aside.length;
    $("aside").replaceChildren(el("h3", "", T.asideTitle),
      ...state.aside.map((x) => actionButton(T.restore + " " + x, { name: "restore", ticket: x })));
  }

  // ── пределы и запуск ──

  const limitsKey = () => "sf-ide:" + boot + ":limits";

  // набранное в полях переживает перезагрузку, как задача и черновики
  function typed(value) {
    try {
      if (value === undefined) return JSON.parse(localStorage.getItem(limitsKey())) || {};
      localStorage.setItem(limitsKey(), JSON.stringify(value));
    } catch { /* хранилище выключено */ }
    return {};
  }

  // → пределы числами или null, пока не все названы
  function limitValues() {
    const values = {};
    for (const name of LIMITS) {
      const text = limits[name].value.trim().replace(",", "."), value = Number(text);
      if (!text || !(value > 0) || !Number.isFinite(value) || WHOLE.includes(name) && !Number.isInteger(value)) return null;
      values[name] = value;
    }
    return values;
  }

  function drawLaunch() {
    // все таски посажены — впереди ещё ревью, приёмка и сдача
    const open = state.phase === "build" && !state.running && Boolean(state.limits);
    $("launch").hidden = !open;
    if (!open) return;
    const saved = typed();
    for (const name of LIMITS) {
      if (!limits[name]) {
        const label = el("label", "limit"), input = el("input");
        input.inputMode = "decimal";
        input.addEventListener("input", () => {
          typed({ ...typed(), [name]: input.value });
          $("go").disabled = !limitValues();
        });
        label.append(el("span", "", T.limitNames[name]), input);
        limits[name] = input;
        $("limits").append(label);
      }
      const value = name in saved ? saved[name] : String(state.limits[name]);
      if (limits[name].value !== value) limits[name].value = value;
    }
    const begun = state.tickets.some((x) => !["pending", "done", "failed"].includes(x.status))
      || state.tickets.every((x) => x.status === "done");
    $("go").textContent = begun ? T.resume : T.start;
    $("go").disabled = !limitValues();
  }

  function drawSpend() {
    const { spend, left } = state;
    const number = (value, digits) => value.toLocaleString(T.locale, { maximumFractionDigits: digits });
    const rows = [[T.spendRuns, spend.runs, 0], [T.spendTokens, spend.tokens, 0], [T.spendUsd, spend.usd, 2]];
    if (left) {
      rows.push([T.leftRuns, left.runs, 0], [T.leftMinutes, left.minutes, 0], [T.leftTokens, left.tokens, 0],
        [T.leftUsd, left.usd, 2], [T.leftHours, left.hours, 1]);
    }
    $("spend").replaceChildren(...rows.flatMap(([name, value, digits]) => [el("dt", "", name),
      el("dd", "", value === null ? T.noNumber : number(value, digits))]));
    $("spend-note").textContent = (spend.no_data ? T.noData + " " + spend.no_data + ". " : "") + T.spendNote;
  }

  async function act(body) {
    show($("notice"), "");
    show($("notice"), await post("/api/action", body));
    refreshSoon();
  }

  // ── начало ──

  function listen() {
    const source = new EventSource(url("/api/events"));
    source.onopen = () => {
      show($("link"), "");
      refreshSoon();
    };
    source.onmessage = (e) => take(JSON.parse(e.data));
    source.onerror = () => show($("link"), source.readyState === EventSource.CLOSED ? T.lost : T.retrying);
  }

  async function begin() {
    document.title = $("title").textContent = T.title;
    document.querySelectorAll("[data-t]").forEach((node) => { node.textContent = T[node.dataset.t]; });
    if (!token) return show($("link"), T.noToken);
    $("stop").textContent = T.stop;
    $("feed").addEventListener("scroll", () => {
      const feed = $("feed");
      follow = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 40;
    });
    $("start").addEventListener("click", () => act({ name: "plan" }));
    $("launch").addEventListener("submit", (e) => {
      e.preventDefault();
      const values = limitValues();
      if (values) act({ name: "build", limits: values });
    });
    $("check").addEventListener("click", () => act({ name: "check" }));
    $("repo").addEventListener("click", () => act({ name: "repo" }));
    $("task").addEventListener("input", () => {
      saveTask($("task").value);
      $("plan").disabled = !$("task").value.trim();
    });
    $("ask-plan").addEventListener("submit", (e) => {
      e.preventDefault();
      const picked = [...$("planners").querySelectorAll("input")].find((x) => x.checked);
      if (!$("plan").disabled) act({ name: "plan", task: $("task").value, model: picked.value });
    });
    $("stop").addEventListener("click", () => act({ name: "stop" }));
    if (!await refresh()) return show($("link"), T.lost);
    boot = state.boot;
    dropOldDrafts();
    $("task").value = saveTask();
    draw();
    $("main").hidden = false;
    listen();
    if (!state.checks) act({ name: "check" });
  }

  begin();
})();
