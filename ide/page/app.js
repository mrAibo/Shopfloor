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
  const limits = {}, limitRows = {};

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
    const [question, ...points] = data.question.split("\n• ");   /* жирным — только вопрос, пояснения — пунктами */
    const title = el("h2", "", question);
    title.id = "card-" + data.card;
    node.setAttribute("aria-labelledby", title.id);
    if (data.header) node.append(el("p", "quiet", data.header));
    node.append(title);
    if (points.length) {
      const list = el("ul", "points");
      list.append(...points.map((point) => el("li", "", point)));
      node.append(list);
    }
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
      drawAll();
      error.textContent = await post("/api/answer", { card: data.card, value });
      if (!error.textContent) return;
      draft(data, kept);
      controls.forEach((c, i) => { c.disabled = off[i]; });
      drawAll();
    };
    node.dataset.type = data.type;
    const draw = { ask: drawChoices, approve: drawApprove, form: drawFields }[data.type] || drawForm;
    node.append(draw(data, send), error);
    return node;
  }

  function drawChoices(data, send) {
    const row = el("div", "choices");
    for (const option of data.options) {
      const button = el("button", option.main ? "main" : "", option.label);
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

  // несколько чисел одной карточкой: пока не все в границах, кнопка закрыта
  function drawFields(data, send) {
    const form = el("form");
    form.noValidate = true;
    const saved = draft(data).fields || {};
    const button = el("button", "main", data.send);
    button.type = "submit";
    const fields = data.options.map((field) => {
      const label = el("label", "limit"), input = el("input");
      input.inputMode = "decimal";
      input.value = saved[field.name] ?? field.value;
      label.append(el("span", "", field.label), input);
      form.append(label);
      return { ...field, input };
    });
    const typed = () => Object.fromEntries(fields.map((f) => [f.name, f.input.value]));
    const changed = () => {
      button.disabled = fields.some((f) => !fits(f.input.value, f.whole, f.max));
    };
    fields.forEach((f) => f.input.addEventListener("input", () => {
      draft(data, { fields: typed() });
      changed();
    }));
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!button.disabled) send(JSON.stringify(typed()));
    });
    changed();
    form.append(button);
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
    drawAll();
    const field = node.querySelector("textarea");
    if (field && document.activeElement === document.body) field.focus();
  }

  // → вопрос снятой карточки строкой для ленты
  function dropCard(data) {
    const node = cards.get(data.card);
    if (!node) return "";
    node.remove();
    cards.delete(data.card);
    drawAll();
    return node.querySelector("h2").textContent + "\n";
  }

  // вопросов агента несколько — одна кнопка на все; ответы идут теми же формами, что и по одному
  const choiceForms = () => [...cards.values()].filter((c) => c.dataset.type === "choose").map((c) => c.querySelector("form"));

  function drawAll() {
    const forms = choiceForms();
    $("all").hidden = forms.length < 2;
    $("answer-all").disabled = forms.some((form) => form.querySelector("button").disabled);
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
      // ответ агента — с пометкой: это не слова пользователя
      const who = data.by === "agent" ? T.agentSaid : T.you;
      addLine("you", asked + (data.value === null ? T.dropped : who + " " + (data.value || T.emptyAnswer)), at);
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
    drawAgent();
    drawFirst();
    drawOutcome();
    drawLanded();
    drawWaiting();
    drawTickets();
    drawLaunch();
    drawReport();
    drawSpend();
    scrollFeed();
  }

  // переключатель: может ли агент из чата отвечать на обычные вопросы; включает только человек, при каждом запуске окна выключен
  function drawAgent() {
    const on = state.agent.answers, button = $("agent-answers");
    button.textContent = T.agentAnswers + ": " + (on ? T.agentOn : T.agentOff);
    button.setAttribute("aria-pressed", String(on));
    button.setAttribute("title", T.agentNote);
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
    // после сдачи таски остаются: «Что сделано» и «Открыть в редакторе»
    $("work").hidden = task && !state.landed;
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
      ...(landed.caveats.length ? [caveats] : []), state.report && state.report.by_user
        ? el("p", "", T.landedByWords + " «" + state.report.by_user + "»") : el("p", "same-model",
          state.report && state.report.deepseek.length ? T.byDeepseek.join(state.report.deepseek.join(", ")) : T.sameModel));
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

  function pressButton(text, press) {
    const button = el("button", "", text);
    button.type = "button";
    button.addEventListener("click", press);
    return button;
  }

  // дело движка: пока он занят, не нажать
  function workButton(text, press) {
    const button = pressButton(text, press);
    button.disabled = state.running;
    return button;
  }

  // ── слова пользователя: окно всегда пустое, набранное не хранится ──

  function askWords(kind, ident) {
    const box = $("words"), about = T.words[kind], form = el("form");
    const title = el("h2", "", about.title + (ident ? " " + ident : ""));
    title.id = "words-title";
    const label = el("label", "own", T.words.label), text = el("textarea"), error = el("p", "error");
    text.rows = 4;
    text.autocomplete = "off";
    label.append(text);
    error.setAttribute("role", "alert");
    const send = el("button", "main", about.send), row = el("div", "choices");
    send.type = "submit";
    send.disabled = true;
    text.addEventListener("input", () => { send.disabled = !text.value.trim(); });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (send.disabled) return;
      send.disabled = true;
      error.textContent = await post("/api/words", { kind, ident, text: text.value });
      send.disabled = false;
      if (error.textContent) return;
      box.close();
      refreshSoon();
    });
    row.append(send, pressButton(T.words.cancel, () => box.close()));
    form.append(title, el("p", "quiet", about.note), label, error, row);
    box.replaceChildren(form);
    box.showModal();
    text.focus();
  }

  // ── что сделано в таске: только посмотреть ──

  async function showDetail(ident) {
    show($("notice"), "");
    let found;
    try {
      found = await (await fetch(url("/api/ticket") + "&ticket=" + encodeURIComponent(ident))).json();
    } catch {
      return show($("notice"), T.lost);
    }
    if (found.error) return show($("notice"), T.errors[found.error] || found.error);
    const { commit, tests } = found, box = $("detail"), files = el("ul");
    files.append(...found.files.map((file) => {
      const line = el("li");
      line.append(el("span", "", file.path + " — " + word(T.changes, file.change)));
      if (file.change !== "deleted") line.append(pressButton(T.openFile, () => act({ name: "open", path: file.path })));
      return line;
    }));
    box.replaceChildren(el("h2", "", T.detailTitle + " " + ident),
      el("p", "", !commit ? T.commit + ": —" : T.commit + " " + commit.sha.slice(0, 12) + " — " + commit.subject + ", "
        + new Date(commit.at * 1000).toLocaleString(T.locale)),
      el("p", "", T.tests + " " + (tests ? tests.passed + " " + T.testsWords[0] + ", " + tests.failed + " " + T.testsWords[1]
        : T.noTests)),
      el("h3", "", T.files), files, ...found.diff.map((file) => {
        const doc = el("details", "doc");
        doc.append(el("summary", "", file.title), el("pre", "", file.text));
        return doc;
      }), pressButton(T.close, () => { box.hidden = true; }));
    box.hidden = false;
    box.scrollIntoView({ block: "nearest" });
  }

  // ── отчёт по требованиям: каждая строка манифеста ──

  const GROUPS = { done: ["done"], placeholder: ["placeholder"], out: ["deferred", "dropped"] };
  let shownReport = "", opened = false;
  function drawReport() {
    const report = state.report, box = $("report");
    box.hidden = !report || !report.requirements.length;
    if (box.hidden) return;
    if (state.landed && !opened) box.open = opened = true;
    const key = JSON.stringify([report, state.phase, state.running]);
    if (key === shownReport) return;
    shownReport = key;
    const rows = report.requirements, known = Object.values(GROUPS).flat(), parts = [];
    $("report-title").textContent = [T.requirements, rows.filter((x) => x.status === "done").length, T.of, rows.length].join(" ");
    for (const [name, title] of Object.entries(T.groups)) {
      const mine = rows.filter((x) => (GROUPS[name] ? GROUPS[name].includes(x.status) : !known.includes(x.status)));
      if (!mine.length) continue;
      const list = el("ul");
      list.append(...mine.map((x) => {
        const line = el("li");
        line.append(el("strong", "", x.id + " — " + word(T.requirementStatuses, x.status)), el("p", "", x.quote));
        if (x.why || x.status !== "done") line.append(el("p", "quiet", x.why || T.noReason));
        if (state.phase !== "task" && x.status !== "dropped" && /^[RG]/.test(x.id)) {
          line.append(workButton(T.drop, () => askWords("drop", x.id)));
        }
        return line;
      }));
      parts.push(el("h3", "", title), list);
    }
    if (report.empty.length) parts.push(el("h3", "", T.emptyVars), el("p", "", report.empty.join(", ")));
    parts.push(el("h3", "", T.howToRun), report.start ? el("pre", "", report.start) : el("p", "quiet", T.noStart));
    $("report-body").replaceChildren(...parts);
  }

  const word = (words, key) => (Object.hasOwn(words, key) ? words[key] : key || "");

  function drawRow(x) {
    const row = el("tr", "ticket " + x.status);
    const task = el("th");
    task.scope = "row";
    task.append(el("span", "num", x.id), el("span", "name", x.title || ""),
      el("span", "badge", T.statuses[x.status] || x.status));
    if (x.why) task.append(el("p", "quiet", x.why));
    if (x.status === "done") task.append(pressButton(T.ticketDone, () => showDetail(x.id)));
    if (x.status === "failed" && state.phase !== "task") task.append(workButton(T.returnTicket, () => askWords("reset", x.id)));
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
    const key = JSON.stringify([state.tickets, state.choices, state.running, state.phase]);
    if (key !== drawn) {
      drawn = key;
      // список, с которого сменили модель, перерисован: фокус клавиатуры остаётся на нём
      const label = (node) => node && node.getAttribute("aria-label");
      const picks = () => [...$("tickets").querySelectorAll("select")];
      const focused = label(picks().find((x) => x === document.activeElement));
      $("tickets").replaceChildren(...state.tickets.map(drawRow));
      if (focused) picks().find((x) => label(x) === focused)?.focus();
    }
    $("plan-table").hidden = !state.tickets.length;
    show($("problem"), state.problem || (state.tickets.length ? "" : T.noTasks));
    $("aside").hidden = !state.aside.length;
    $("aside").replaceChildren(el("h3", "", T.asideTitle),
      ...state.aside.map((x) => workButton(T.restore + " " + x, () => act({ name: "restore", ticket: x }))));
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

  // → набранный предел числом или null
  function fits(typed, whole, max = Infinity) {
    const text = typed.trim().replace(",", "."), value = Number(text);
    return !text || !(value > 0) || !Number.isFinite(value) || value > max || whole && !Number.isInteger(value) ? null : value;
  }

  // → пределы числами или null, пока не все названы; по подписке предела в долларах сервер не предлагает
  function limitValues() {
    const values = {};
    for (const name of LIMITS.filter((key) => key in state.limits)) {
      values[name] = fits(limits[name].value, WHOLE.includes(name));
      if (values[name] === null) return null;
    }
    return values;
  }

  function drawLaunch() {
    // все таски посажены — впереди ещё ревью, приёмка и сдача
    const open = state.phase === "build" && !state.running && Boolean(state.limits);
    $("launch").hidden = $("as-is").hidden = !open;
    if (!open) return;
    $("limits-note").textContent = state.billing === "subscription" ? T.limitsNotePlan : T.limitsNote;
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
        limitRows[name] = label;
        $("limits").append(label);
      }
      limitRows[name].hidden = !(name in state.limits);
      if (!(name in state.limits)) continue;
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
    const plan = state.billing === "subscription";
    const rows = [[T.spendRuns, spend.runs, 0], [T.spendTokens, spend.tokens, 0],
      [plan ? T.spendUsdPlan : T.spendUsd, spend.usd, 2]];
    if (left) {
      rows.push([T.leftRuns, left.runs, 0], [T.leftMinutes, left.minutes, 0], [T.leftTokens, left.tokens, 0]);
      if (left.usd !== null) rows.push([T.leftUsd, left.usd, 2]);
      rows.push([T.leftHours, left.hours, 1]);
    }
    $("spend").replaceChildren(...rows.flatMap(([name, value, digits]) => [el("dt", "", name),
      el("dd", "", value === null ? T.noNumber : number(value, digits))]));
    $("spend-note").textContent = (spend.no_data ? T.noData + " " + spend.no_data + ". " : "")
      + (plan ? T.spendNotePlan : T.spendNote);
    drawQuota();
    drawForecast();
  }

  // ── прогноз по истории ──

  function drawForecast() {
    const rows = state.forecast;
    $("forecast").hidden = !rows;
    if (!rows) return;
    const number = (value, digits) => value.toLocaleString(T.locale, { maximumFractionDigits: digits });
    const range = ([low, high], digits) => (number(low, digits) === number(high, digits) ? number(low, digits)
      : number(low, digits) + "–" + number(high, digits));
    $("forecast-rows").replaceChildren(...rows.map((row) => {
      const line = el("tr");
      line.append(el("th", "", T.forecastRows[row.model]));
      line.lastChild.scope = "row";
      if (row.state === "ok") {
        line.append(...[["tokens", 0], ["minutes", 0], ["usd", 2]].map(([key, digits]) =>
          el("td", "number", range(row[key], digits))));
      } else {
        const none = el("td", "quiet", row.state === "few" ? T.forecastFew : T.noNumber);
        none.colSpan = 3;
        line.append(none);
      }
      line.append(el("td", "number", String(row.count)));
      return line;
    }));
  }

  // ── лимит подписки ──

  let resetTimer = 0;
  const moment = (seconds) => new Date(seconds * 1000).toLocaleString(T.locale,
    { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

  // значение после времени сброса — прежнее, а не нынешнее: это проверяется и здесь, без нового состояния с сервера
  function quotaLine(row) {
    const name = T.windows[row.window] || row.window;
    const parts = [];
    if (row.stale || row.resets !== null && Date.now() / 1000 >= row.resets) {
      parts.push(T.quotaStale + (row.resets === null ? "" : " " + moment(row.resets)));
    } else {
      parts.push(row.left === null ? T.quotaNoShare : T.quotaLeft + " " + row.left + "%",
        T.quotaStatus[row.status] || row.status,
        row.resets === null ? T.quotaNoReset : T.quotaResets + " " + moment(row.resets));
      if (row.overage) parts.push(T.quotaOverage);
    }
    if (row.seen !== null) parts.push(T.quotaSeen + " " + moment(row.seen));
    return name + ": " + parts.filter(Boolean).join(" · ");
  }

  function drawQuota() {
    const rows = state.rate || [];
    $("quota").hidden = state.billing !== "subscription";
    $("rate").replaceChildren(...(rows.length ? rows.map(quotaLine) : [T.quotaNone]).map((text) => el("li", "", text)));
    const input = $("reserve");
    if (document.activeElement !== input) input.value = String(state.reserve);
    clearTimeout(resetTimer);
    const next = rows.map((row) => row.resets).filter((at) => at !== null && at * 1000 > Date.now());
    if (next.length) resetTimer = setTimeout(refreshSoon, Math.min(Math.min(...next) * 1000 - Date.now() + 500, 2e9));
  }

  // ── лента целиком ──

  let copiedTimer = 0;
  async function copyFeed() {
    const lines = [...$("feed").querySelectorAll("li")].map((line) =>
      line.querySelector("time").textContent + " " + line.querySelector("span").textContent);
    let done = true;
    try {
      await navigator.clipboard.writeText(lines.join("\n").split(token).join("…"));
    } catch {
      done = false;
    }
    clearTimeout(copiedTimer);
    $("copied").textContent = done ? T.copied : T.notCopied;
    if (done) copiedTimer = setTimeout(() => { $("copied").textContent = ""; }, 2000);
  }

  // ── размеры ленты ──
  // Границу двигают мышью и стрелками. Помнит cookie, а не localStorage: порт окна с каждым запуском новый.

  const STEP = 24;
  const SIZES = {
    split: { name: "sf-side", css: "--side", box: "side", of: () => $("main").getBoundingClientRect().width,
             axis: "clientX", side: "width", sign: -1, least: "16rem", most: "70%", keys: { ArrowLeft: 1, ArrowRight: -1 } },
    grip: { name: "sf-feed", css: "--feed", box: "feed", of: () => window.innerHeight,
            axis: "clientY", side: "height", sign: 1, least: "8rem", most: "85vh", keys: { ArrowDown: 1, ArrowUp: -1 } },
  };

  function resizable(id) {
    const size = SIZES[id], handle = $(id);
    const measure = () => $(size.box).getBoundingClientRect()[size.side];
    const told = () => handle.setAttribute("aria-valuenow", Math.round(100 * measure() / size.of()) || 0);
    // px === null — исходный размер
    const set = (px, keep = true) => {
      if (px === null) $("main").style.removeProperty(size.css);
      else $("main").style.setProperty(size.css, "clamp(" + size.least + ", " + Math.round(px) + "px, " + size.most + ")");
      if (keep) document.cookie = size.name + "=" + (px === null ? "; max-age=0" : Math.round(px) + "; max-age=31536000")
        + "; path=/; SameSite=Strict";
      told();
    };
    handle.setAttribute("aria-label", T[id]);
    handle.setAttribute("title", T.resizeHint);
    handle.addEventListener("keydown", (e) => {
      if (e.key !== "Home" && !Object.hasOwn(size.keys, e.key)) return;
      e.preventDefault();
      set(e.key === "Home" ? null : measure() + STEP * size.keys[e.key]);
    });
    handle.addEventListener("dblclick", () => set(null));
    handle.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      e.preventDefault();
      handle.focus();
      handle.setPointerCapture(e.pointerId);
      const from = e[size.axis], start = measure();
      handle.onpointermove = (m) => set(start + size.sign * (m[size.axis] - from));
      handle.onlostpointercapture = () => { handle.onpointermove = null; };
    });
    const kept = new RegExp("(?:^|; )" + size.name + "=(\\d+)").exec(document.cookie);
    if (kept) set(Number(kept[1]), false);
    else told();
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
    $("cards").addEventListener("input", drawAll);
    $("cards").addEventListener("change", drawAll);
    $("answer-all").addEventListener("click", () => choiceForms().forEach((form) => form.requestSubmit()));
    $("select-all").addEventListener("click", () => window.getSelection().selectAllChildren($("feed")));
    $("copy-all").addEventListener("click", copyFeed);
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
    $("reserve").addEventListener("change", () => {
      const value = Number($("reserve").value.trim());
      if (!$("reserve").value.trim() || !Number.isInteger(value) || value < 0 || value > 100) {
        show($("notice"), T.reserveWrong);
        return;
      }
      act({ name: "reserve", reserve: value });
    });
    $("ask-plan").addEventListener("submit", (e) => {
      e.preventDefault();
      const picked = [...$("planners").querySelectorAll("input")].find((x) => x.checked);
      if (!$("plan").disabled) act({ name: "plan", task: $("task").value, model: picked.value });
    });
    $("stop").addEventListener("click", () => act({ name: "stop" }));
    $("agent-answers").addEventListener("click", () => act({ name: "agent-answers", on: !state.agent.answers }));
    $("as-is").addEventListener("click", () => askWords("finish", ""));
    if (!await refresh()) return show($("link"), T.lost);
    boot = state.boot;
    dropOldDrafts();
    $("task").value = saveTask();
    draw();
    $("main").hidden = false;
    Object.keys(SIZES).forEach(resizable);
    listen();
    if (!state.checks) act({ name: "check" });
  }

  begin();
})();
