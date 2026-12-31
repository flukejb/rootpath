import { Terminal } from "./vendor/xterm.mjs";
import { FitAddon } from "./vendor/addon-fit.mjs";

const $ = (id) => document.getElementById(id);

/** Build an element. Strings become text, so nothing here can inject markup. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node && key !== "style") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

/** The small part of Markdown the course uses. */
function inline(text) {
  const out = [];
  const token = /`([^`]+)`|\*\*([^*]+)\*\*|\*([^*\s][^*]*)\*/g;
  let last = 0;
  for (const m of text.matchAll(token)) {
    out.push(text.slice(last, m.index));
    if (m[1] !== undefined) out.push(el("code", {}, m[1]));
    else if (m[2] !== undefined) out.push(el("strong", {}, ...inline(m[2])));
    else out.push(el("em", {}, m[3]));
    last = m.index + m[0].length;
  }
  out.push(text.slice(last));
  return out;
}
function markdown(text) {
  const out = [];
  text.split(/```\w*\n?/).forEach((part, i) => {
    if (i % 2) return out.push(el("pre", {}, el("code", {}, part.replace(/\n$/, ""))));
    for (const block of part.split(/\n\s*\n/)) {
      const lines = block.trim().split("\n");
      if (!lines[0]) continue;
      if (lines.every((l) => l.startsWith("- "))) out.push(el("ul", {}, lines.map((l) => el("li", {}, inline(l.slice(2))))));
      else if (lines.every((l) => /^\d+\. /.test(l))) out.push(el("ol", {}, lines.map((l) => el("li", {}, inline(l.replace(/^\d+\. /, ""))))));
      else out.push(el("p", {}, inline(lines.join(" "))));
    }
  });
  return out;
}

async function api(path, body) {
  const res = await fetch(`/api/${path}`, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const text = await res.text();
  let data;
  try { data = JSON.parse(text); } catch { data = { error: text }; }
  if (!res.ok) throw new Error(data.error || `The server answered ${res.status}.`);
  return data;
}

function ask(title, text, yes) {
  const box = $("ask");
  box.querySelector("h2").textContent = title;
  box.querySelector("p").textContent = text;
  box.querySelector(".primary").textContent = yes;
  box.returnValue = "no";
  box.showModal();
  return new Promise((done) => box.addEventListener("close", () => done(box.returnValue === "yes"), { once: true }));
}

/* ---- Course and progress ---- */

let course, order, progress;
let current = null; // the exercise on screen

const record = (id) => (progress.exercises[id] ??= { completed_at: null, hints: 0, draft: "" });
const isDone = (ex) => Boolean(progress.exercises[ex.id]?.completed_at);
const doneIn = (list) => list.filter(isDone).length;

async function loadCourse() {
  course = await api("course");
  progress = course.progress;
  order = [];
  course.levels.forEach((level, n) => {
    level.n = n + 1;
    level.all = [];
    level.lessons.forEach((lesson) => lesson.exercises.forEach((ex) => {
      Object.assign(ex, { level, lesson });
      level.all.push(ex);
      order.push(ex);
    }));
  });
}

/** Where "Continue" goes: the next unfinished exercise from the last one opened. */
function nextUp() {
  const at = Math.max(0, order.findIndex((ex) => ex.id === progress.position));
  return order.slice(at).find((ex) => !isDone(ex)) || order.find((ex) => !isDone(ex)) || null;
}

function drawTotal() {
  const done = doneIn(order);
  $("total").replaceChildren(
    el("span", {}, `${done} of ${order.length} done`),
    el("div", { class: "meter", "aria-hidden": "true" }, el("i", { style: `width:${(100 * done) / order.length}%` })));
}

/* ---- Level map ---- */

function ground(i, n) {
  // Light for everyday use, dark from the kernel down. Mid greys are skipped so text stays readable.
  const split = course.levels.findIndex((l) => l.id === "kernel");
  if (split < 0 || i < split) {
    const t = i / Math.max(1, (split < 0 ? n : split) - 1);
    return `--ground:oklch(${0.95 - 0.17 * t} ${0.012 + 0.03 * t} 255);--ink:#14213a;--tick:#1f4fb0`;
  }
  const t = (i - split) / Math.max(1, n - split - 1);
  return `--ground:oklch(${0.36 - 0.14 * t} ${0.06 - 0.02 * t} 262);--ink:#e9effa;--tick:#f2b33d`;
}

function drawMap() {
  const next = nextUp();
  const done = doneIn(order);
  const levels = course.levels.map((level, i) => el("details", { class: "level", open: next?.level === level, style: ground(i, course.levels.length) },
    el("summary", {},
      el("span", { class: "num" }, String(level.n)),
      el("h2", {}, level.title),
      el("span", { class: "count" }, `${doneIn(level.all)} of ${level.all.length}`),
      el("p", { class: "sum" }, level.summary),
      el("span", { class: "ticks", "aria-hidden": "true" }, level.lessons.flatMap((lesson, li) =>
        lesson.exercises.map((ex, ei) => el("i", { class: `${isDone(ex) ? "done" : ""} ${li && !ei ? "gap" : ""}` }))))),
    el("div", { class: "lessons" }, level.lessons.map((lesson) => el("div", {},
      el("h3", {}, lesson.title),
      el("ul", {}, lesson.exercises.map((ex) => el("li", {},
        el("a", { href: `#/x/${ex.id}`, class: isDone(ex) && "done", "aria-label": `${ex.title}${isDone(ex) ? ", done" : ""}` }, el("span", {}, ex.title)))))))))) ;
  $("map").replaceChildren(
    el("div", { class: "map-side" },
      el("h1", {}, course.tagline),
      el("p", {}, "Read the task on the left, type real commands on the right. The machine you practise on is disposable, so you can't break anything that matters."),
      next ? el("a", { class: "primary", href: `#/x/${next.id}` }, done ? `Continue: ${next.title}` : "Start with the first command")
        : el("p", {}, "You have finished every exercise."),
      el("dl", {},
        el("dt", {}, String(done)), el("dd", {}, `of ${order.length} exercises done`),
        el("dt", {}, String(course.levels.filter((l) => doneIn(l.all) === l.all.length).length)), el("dd", {}, `of ${course.levels.length} levels finished`)),
      (done > 0 || progress.position) && el("button", { class: "link", onclick: clearProgress }, "Clear all progress")),
    el("div", { class: "strata" }, levels));
}

async function clearProgress() {
  if (!await ask("Clear all progress?", "This removes every completed exercise, saved answer and note. It can't be undone.", "Clear progress")) return;
  await api("progress/clear", {});
  await loadCourse();
  route();
}

/* ---- Exercise ---- */

function drawExercise() {
  const { ex } = current;
  const { level, lesson } = ex;
  const saved = record(ex.id);
  const first = lesson.exercises[0] === ex;

  $("crumb").textContent = `Level ${level.n}, ${level.title}: ${lesson.title}`;
  current.feedback = el("div", { role: "status" });
  current.hints = el("ul", { class: "hints" });
  current.input = ex.answer ? el("input", {
    value: saved.draft, "aria-label": "Your answer", placeholder: "Your answer", autocomplete: "off", spellcheck: false, autocapitalize: "off",
    oninput: (e) => { saved.draft = e.target.value; later(`draft:${ex.id}`, () => api("save", { id: ex.id, draft: saved.draft })); },
  }) : null;
  const checkButton = el("button", { class: ex.answer ? "primary" : "", type: "submit" }, ex.answer ? "Check answer" : "Check my work");
  current.hintButton = ex.hints.length ? el("button", { type: "button", onclick: showHint }) : null;
  const note = el("span", { class: "saved", role: "status" });

  const sheet = $("sheet");
  sheet.replaceChildren(
    el("nav", { class: "steps", "aria-label": "Exercises in this lesson" }, lesson.exercises.map((other, i) =>
      el("a", { href: `#/x/${other.id}`, class: isDone(other) && "done", title: other.title,
        "aria-label": `${i + 1}: ${other.title}${isDone(other) ? ", done" : ""}`, "aria-current": other === ex && "step" }, String(i + 1)))),
    el("details", { class: "fold", open: first }, el("summary", {}, lesson.title), el("div", {}, markdown(lesson.intro))),
    el("h1", {}, ex.title),
    el("div", { class: "prompt" }, markdown(ex.prompt)),
    el("form", { onsubmit: (e) => { e.preventDefault(); check(true); } },
      ex.answer && el("div", { class: "answer" }, current.input, checkButton),
      el("div", { class: "tools" },
        !ex.answer && checkButton, current.hintButton,
        el("button", { type: "button", onclick: showSolution }, "Show solution"),
        el("button", { type: "button", onclick: startOver, title: "Put the files and services for this exercise back to how they started" }, "Start over"))),
    current.hints, current.feedback,
    el("details", { class: "fold notes", open: Boolean(progress.notes[lesson.id]) }, el("summary", {}, "My notes on this lesson"),
      el("div", {}, el("textarea", {
        value: progress.notes[lesson.id] || "", "aria-label": "Notes",
        oninput: (e) => {
          progress.notes[lesson.id] = e.target.value;
          note.textContent = "Saving";
          later(`note:${lesson.id}`, () => api("save", { lesson: lesson.id, note: progress.notes[lesson.id] })
            .then(() => { note.textContent = "Saved"; }, () => { note.textContent = "Not saved. Is the server running?"; }));
        },
      }), note)));
  sheet.scrollTop = 0;
  for (let i = 0; i < saved.hints; i++) addHint(i);
  labelHint();
}

function addHint(i) {
  if (current.ex.hints[i]) current.hints.append(el("li", {}, inline(current.ex.hints[i])));
}
function labelHint() {
  if (!current.hintButton) return;
  const shown = current.hints.children.length;
  const total = current.ex.hints.length;
  current.hintButton.disabled = shown >= total;
  current.hintButton.textContent = shown >= total ? "No more hints" : total > 1 ? `Hint ${shown + 1} of ${total}` : "Hint";
}
function showHint() {
  addHint(current.hints.children.length);
  labelHint();
  const { ex } = current;
  record(ex.id).hints = current.hints.children.length;
  api("save", { id: ex.id, hints: record(ex.id).hints }).catch(() => {});
}

async function showSolution(event) {
  const here = current;
  event.target.disabled = true;
  try {
    const { solution } = await api("reveal", { id: here.ex.id });
    if (here !== current) return;
    here.hints.append(el("li", {}, el("p", {}, "One way to do it. Type it yourself, it sticks better:"), el("pre", {}, el("code", {}, solution))));
  } catch (err) { event.target.disabled = false; say("no", err.message); }
}

async function startOver() {
  const here = current;
  here.passed = false;
  here.feedback.replaceChildren();
  await prepare(here, true);
  if (here === current && here.ready) say("no", "Back to the starting state. Commands you ran before this no longer count.");
  term.focus();
}

function say(kind, ...content) {
  current.feedback.replaceChildren(el("div", { class: `say ${kind}` }, ...content.map((c) => (typeof c === "string" ? el("p", {}, c) : c))));
}

function celebrate(explain) {
  const next = order[order.indexOf(current.ex) + 1];
  say("yes", el("p", {}, el("strong", {}, "Done. "), ...inline(explain)),
    next ? el("a", { class: "primary", href: `#/x/${next.id}` }, next.level === current.ex.level ? `Next: ${next.title}` : `Next level: ${next.level.title}`)
      : el("a", { class: "primary", href: "#/" }, "Back to the levels"));
  current.feedback.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

async function prepare(here, restart = false) {
  here.ready = false;
  try {
    await api("open", { id: here.ex.id, restart });
    here.ready = true;
  } catch (err) {
    if (here === current) say("no", `This exercise isn't ready: ${err.message}`);
  }
}

/** Runs after every command, and when you press the button. One at a time. */
async function check(manual) {
  const here = current;
  if (!here || here.passed) return;
  if (!here.ready) {
    if (!manual) return;
    await prepare(here);
    if (!here.ready) return;
  }
  if (here.checking) { here.again = true; return; }
  here.checking = true;
  try {
    const result = await api("check", { id: here.ex.id, answer: here.input?.value, manual });
    if (result.passed) {
      record(here.ex.id).completed_at = Date.now() / 1000;
      here.passed = true;
      drawTotal();
      if (here === current) {
        document.querySelector(".steps [aria-current]")?.classList.add("done");
        celebrate(result.explain);
      }
    } else if (manual && here === current) say("no", el("p", {}, ...inline(result.message)));
  } catch (err) {
    if (manual && here === current) say("no", err.message);
  } finally {
    here.checking = false;
    if (here.again) { here.again = false; if (here === current) check(false); }
  }
}

const timers = new Map();
function later(key, job) {
  clearTimeout(timers.get(key)?.id);
  timers.set(key, { job, id: setTimeout(() => { timers.delete(key); job(); }, 400) });
}
/** Save anything still waiting before the page goes away. */
addEventListener("pagehide", () => {
  for (const { id, job } of timers.values()) { clearTimeout(id); job(); }
  timers.clear();
});

/* ---- Terminal ---- */

const term = new Terminal({
  fontFamily: '"Plex Mono", ui-monospace, Menlo, Consolas, monospace', fontSize: 15, lineHeight: 1.25,
  cursorBlink: true, scrollback: 5000, allowProposedApi: false, macOptionIsMeta: true,
  theme: {
    background: "#0d1420", foreground: "#dbe4f1", cursor: "#f2b33d", cursorAccent: "#0d1420", selectionBackground: "#35507f",
    black: "#1b2638", red: "#ff8576", green: "#79d6a2", yellow: "#f2c265", blue: "#82aaff", magenta: "#d2a1f5", cyan: "#76d3e0", white: "#dbe4f1",
    brightBlack: "#71819c", brightRed: "#ffa79b", brightGreen: "#9be8bd", brightYellow: "#ffd98c", brightBlue: "#a9c4ff", brightMagenta: "#e3c1fb", brightCyan: "#9fe6f0", brightWhite: "#ffffff",
  },
});
const fit = new FitAddon();
term.loadAddon(fit);
let socket = null, replaying = false, retry = 0, wasOpen = false;
const encoder = new TextEncoder();

term.parser.registerOscHandler(7777, () => {
  // The shell finished a command. Exercises that need a typed answer wait for the button.
  if (!replaying && current && !current.input) check(false);
  return true;
});
term.onData((data) => {
  // While old output replays, xterm may answer old queries. Those must not reach the shell.
  if (!replaying && socket?.readyState === WebSocket.OPEN) socket.send(encoder.encode(data));
});
term.onBinary((data) => {
  if (!replaying && socket?.readyState === WebSocket.OPEN) socket.send(Uint8Array.from(data, (c) => c.charCodeAt(0)));
});
const sendSize = () => {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ cols: term.cols, rows: term.rows }));
};
term.onResize(sendSize);
new ResizeObserver(() => { if ($("term").offsetWidth) fit.fit(); }).observe($("term"));

function lamp(kind, text, detail, action) {
  $("lamp").className = `lamp ${kind}`;
  $("lampText").textContent = text;
  const cover = $("cover");
  cover.hidden = !detail;
  if (detail) cover.replaceChildren(el("p", {}, detail), action ? el("button", { onclick: action }, "Try again") : "");
}

function connect() {
  clearTimeout(connect.timer);
  if (socket && socket.readyState <= WebSocket.OPEN) return;
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/term`);
  ws.binaryType = "arraybuffer";
  socket = ws;
  let firstMessage = true;
  ws.onopen = () => {
    retry = 0;
    wasOpen = true;
    lamp("ready", "student@lab");
    sendSize();
  };
  ws.onmessage = (event) => {
    const data = new Uint8Array(event.data);
    if (firstMessage) {
      firstMessage = false;
      term.reset();
      replaying = true;
      term.write(data, () => { replaying = false; });
    } else term.write(data);
  };
  ws.onclose = (event) => {
    if (socket !== ws) return;
    socket = null;
    if (resetting) return;
    if (event.code === 4000) return connect(); // you typed exit: open a new shell
    explainOutage();
  };
}

/** The socket is down. Ask the server why, and keep trying. */
async function explainOutage() {
  let wait = Math.min(8000, 700 * 2 ** retry++);
  try {
    const { status, detail } = await api("lab");
    if (status === "error") return lamp("error", "Not running", detail, () => { lamp("busy", "Starting", "Trying again"); connect(); });
    if (status === "building") { wait = 3000; lamp("busy", "Building", detail); }
    else if (status !== "ready") { wait = 1000; lamp("busy", "Starting", "Starting your practice machine"); }
    else lamp("busy", "Reconnecting");
  } catch {
    lamp("error", "Server not reachable", wasOpen ? null : "The server isn't answering. Start it with ./run and this page will connect by itself.");
  }
  connect.timer = setTimeout(connect, wait);
}

let resetting = false;
$("reset").addEventListener("click", async () => {
  if (!await ask("Reset the practice machine?", "Everything on it is thrown away and a fresh one starts. Your progress, answers and notes are kept.", "Reset machine")) return;
  resetting = true;
  $("reset").disabled = true;
  lamp("busy", "Resetting", "Starting a fresh machine");
  try {
    await api("lab/reset", {});
    resetting = false;
    socket = null;
    connect();
    if (current) await prepare(current);
  } catch (err) {
    lamp("error", "Not running", err.message, connect);
  } finally {
    resetting = false;
    $("reset").disabled = false;
  }
});

/* ---- Pane divider ---- */

const setSplit = (pct) => {
  const value = Math.min(70, Math.max(25, pct));
  $("main").style.setProperty("--split", `${value}%`);
  localStorage.setItem("split", value);
};
$("grip").addEventListener("pointerdown", (e) => {
  e.preventDefault();
  $("grip").setPointerCapture(e.pointerId);
  const move = (m) => setSplit((100 * m.clientX) / innerWidth);
  $("grip").addEventListener("pointermove", move);
  $("grip").addEventListener("lostpointercapture", () => $("grip").removeEventListener("pointermove", move), { once: true });
});
$("grip").addEventListener("keydown", (e) => {
  const step = { ArrowLeft: -2, ArrowRight: 2 }[e.key];
  if (step) setSplit(parseFloat(localStorage.getItem("split") || 42) + step);
});

/* ---- Routing ---- */

async function route() {
  const id = location.hash.match(/^#\/x\/([a-z0-9-]+)$/)?.[1];
  const ex = order.find((e) => e.id === id);
  drawTotal();
  if (!ex) {
    current = null;
    $("main").className = "home";
    $("crumb").textContent = "";
    document.title = course.name;
    drawMap();
    return;
  }
  const here = (current = { ex, passed: isDone(ex), ready: false });
  progress.position = ex.id;
  document.title = `${ex.title} · ${course.name}`;
  $("main").className = "work";
  drawExercise();
  if (!term.element) term.open($("term"));
  fit.fit();
  connect();
  term.focus();
  if (here.passed) {
    api("reveal", { id: ex.id, explain_only: true }).then(({ explain }) => { if (here === current && explain) celebrate(explain); }).catch(() => {});
  }
  await prepare(here);
}

if (localStorage.getItem("split")) setSplit(parseFloat(localStorage.getItem("split")));
try {
  await Promise.all([loadCourse(), document.fonts.load('15px "Plex Mono"')]);
  addEventListener("hashchange", route);
  route();
} catch (err) {
  $("map").replaceChildren(el("p", {}, `Could not load the course: ${err.message}`));
}
