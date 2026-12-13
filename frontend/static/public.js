import {request, writeStatus} from "./api.js";

const nav = document.querySelector(".menuBtn");
const navLinks = document.querySelector("#publicNav");
const dialog = document.querySelector("#dialog");

function closeMenu() {
  navLinks.classList.remove("open");
  nav.setAttribute("aria-expanded", "false");
}

nav.addEventListener("click", () => {
  nav.setAttribute("aria-expanded", String(navLinks.classList.toggle("open")));
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && navLinks.classList.contains("open")) {
    closeMenu();
    nav.focus();
  }
});
navLinks.addEventListener("click", event => {
  const link = event.target.closest("a");
  if (!link) return;
  closeMenu();
  document.querySelector(link.hash)?.querySelector("h2")?.focus({preventScroll: true});
});

document.querySelector("[data-action=pause]").addEventListener("click", ({currentTarget: control}) => {
  const paused = document.querySelector("#brands").classList.toggle("paused");
  control.setAttribute("aria-pressed", String(paused));
  control.setAttribute("aria-label", paused ? "تشغيل حركة الماركات" : "إيقاف حركة الماركات");
  control.querySelector("use").setAttribute("href", paused ? "#play" : "#pause");
});

function openMessage(kind) {
  const question = kind === "question";
  const template = document.querySelector(question ? "#question-form" : "#feedback-form");
  document.querySelector("#dialogTitle").textContent = question ? "عندك سؤال؟" : "شكوى أو اقتراح";
  document.querySelector("#dialogBody").replaceChildren(template.content.cloneNode(true));
  const form = dialog.querySelector(".fields");
  const status = form.querySelector(".message");
  const submit = form.querySelector("[type=submit]");
  let submissionId = crypto.randomUUID();
  let pending = false;
  let sent = false;
  form.addEventListener("input", () => {
    if (!pending && !sent) submissionId = crypto.randomUUID();
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (pending || sent) return;
    pending = true;
    const body = Object.fromEntries(new FormData(form));
    for (const field of Object.keys(body)) body[field] = body[field].trim();
    if (!question) {
      body.name ||= null;
      body.contact_number ||= null;
    }
    submit.disabled = true;
    const fields = [...form.elements].filter(element => element !== submit);
    fields.forEach(element => { element.disabled = true; });
    writeStatus(status, "جارٍ الإرسال…");
    try {
      await request(question ? "/api/public/questions" : "/api/public/feedback", {
        method: "POST", body: {...body, submission_id: submissionId},
      });
      form.reset();
      sent = true;
      writeStatus(status, question ? "وصل سؤالك للإدارة." : "وصلت رسالتك للإدارة.");
    } catch (error) {
      const message = error.status === 429 ? "حاول مرة ثانية بعد دقيقة."
        : error.status === 422 ? "راجع النص ورقم التواصل إذا أدخلته."
        : "تعذّر الإرسال. جرّب مرة ثانية.";
      writeStatus(status, message, true);
    } finally {
      pending = false;
      if (!sent) {
        submit.disabled = false;
        fields.forEach(element => { element.disabled = false; });
      }
    }
  });
  dialog.showModal();
  form.querySelector("textarea").focus();
}

document.querySelector("[data-action=ask]").addEventListener("click", () => openMessage("question"));
document.querySelector("[data-action=feedback]").addEventListener("click", () => openMessage("feedback"));

if (!matchMedia("(prefers-reduced-motion: reduce)").matches && "IntersectionObserver" in window) {
  const reveals = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("reveal-in");
      reveals.unobserve(entry.target);
    }
  }, {threshold: 0.12});
  document.querySelectorAll("[data-reveal]").forEach(section => reveals.observe(section));
}

const analyticsKey = "crystal.analytics.session";
const idleTime = 30 * 60 * 1000;
let sessionRecord;
let countedSession;
const viewed = new Map();

function sendEvent(kind, sessionId, departmentId = null, eventId = crypto.randomUUID()) {
  request("/api/public/analytics/events", {
    method: "POST", keepalive: true,
    body: {kind, session_id: sessionId, department_id: departmentId, event_id: eventId},
  }).catch(() => {});
}

function currentSession() {
  const now = Date.now();
  try {
    const shared = JSON.parse(localStorage.getItem(analyticsKey));
    if (shared?.id && (!sessionRecord || shared.lastActive >= sessionRecord.lastActive)) {
      sessionRecord = shared;
    }
  } catch {
    // The tab can still count activity when storage is unavailable.
  }
  if (!sessionRecord || now - sessionRecord.lastActive >= idleTime) {
    sessionRecord = {id: crypto.randomUUID(), lastActive: 0};
  }
  if (now - sessionRecord.lastActive >= 15000) {
    sessionRecord.lastActive = now;
    try { localStorage.setItem(analyticsKey, JSON.stringify(sessionRecord)); } catch {}
  }
  if (countedSession !== sessionRecord.id) {
    countedSession = sessionRecord.id;
    sendEvent("visit", countedSession, null, countedSession);
  }
  return countedSession;
}

currentSession();
document.addEventListener("click", event => {
  const link = event.target.closest("a[data-gini], a[data-contact]");
  if (!link) return;
  const department = link.closest("[data-department]");
  sendEvent(link.dataset.contact || "gini_click", currentSession(),
    department ? Number(department.dataset.department) : null);
});

const visibleCards = new Set();
const timers = new Map();
function stopTimer(card) {
  clearTimeout(timers.get(card));
  timers.delete(card);
}
function startTimer(card) {
  if (document.hidden || timers.has(card)) return;
  timers.set(card, setTimeout(() => {
    timers.delete(card);
    if (document.hidden || !visibleCards.has(card)) return;
    const session = currentSession();
    if (viewed.get(card) === session) return;
    viewed.set(card, session);
    sendEvent("department_view", session, Number(card.dataset.department));
  }, 1000));
}

if ("IntersectionObserver" in window) {
  const cards = new IntersectionObserver(entries => {
    for (const {target, intersectionRatio} of entries) {
      if (intersectionRatio >= .5) {
        visibleCards.add(target);
        startTimer(target);
      } else {
        visibleCards.delete(target);
        stopTimer(target);
      }
    }
  }, {threshold: .5});
  document.querySelectorAll("[data-department]").forEach(card => cards.observe(card));
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    for (const card of timers.keys()) stopTimer(card);
  } else {
    currentSession();
    visibleCards.forEach(startTimer);
  }
});
for (const event of ["pointerdown", "keydown", "scroll"]) {
  let lastActivity = 0;
  window.addEventListener(event, () => {
    const now = Date.now();
    if (now - lastActivity >= 15000) {
      lastActivity = now;
      const previous = countedSession;
      if (currentSession() !== previous) visibleCards.forEach(startTimer);
    }
  }, {passive: true});
}
