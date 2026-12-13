import {request, writeStatus} from "./api.js";

const $ = selector => document.querySelector(selector);
const dash = $("#dash");
const dialog = $("#dialog");
const tabTitles = {
  analytics: "الإحصائيات", settings: "بيانات الموقع", questions: "الأسئلة والأجوبة", feedback: "الشكاوى والاقتراحات",
};
const groups = {
  departments: "الأقسام", gini: "جني", social: "حسابات التواصل", location: "الموقع والدوام", warranty: "الضمان",
};
const platforms = {instagram: "إنستغرام", tiktok: "تيك توك", facebook: "فيسبوك", telegram: "تيليغرام", other: "أخرى"};
const days = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"];
const formatDate = new Intl.DateTimeFormat("ar-IQ", {timeZone: "Asia/Baghdad", dateStyle: "medium", timeStyle: "short"});
let csrf;
let tab = "analytics";
let group = "departments";
let questionList = "incoming";
let feedbackKind = "";
let feedbackStatus = "";
let period = "today";
let range = null;
let pageOffset = 0;
let renderId = 0;

const escape = value => String(value ?? "").replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const action = (key, caption, id = "", style = "out") =>
  `<button type="button" class="btn ${style}" data-action="${key}" data-id="${escape(id)}">${escape(caption)}</button>`;
const field = (name, caption, value = "", type = "text", required = true, extra = "") =>
  `<label>${caption}<input name="${name}" type="${type}" value="${escape(value)}" ${required ? "required" : ""} ${extra}></label>`;
const area = (name, caption, value, maxlength, required = true) =>
  `<label>${caption}<textarea name="${name}" maxlength="${maxlength}" ${required ? "required" : ""}>${escape(value)}</textarea></label>`;
const options = (list, selected) => Object.entries(list).map(([key, label]) =>
  `<option value="${escape(key)}" ${key === selected ? "selected" : ""}>${escape(label)}</option>`
).join("");
const select = (name, caption, list, selected) =>
  `<label>${caption}<select name="${name}">${options(list, selected)}</select></label>`;
const form = (body, caption = "حفظ") =>
  `<form class="fields">${body}<div><button class="btn" type="submit">${caption}</button></div><p class="message" role="status"></p></form>`;
const empty = message => `<p class="empty card">${message}</p>`;
const row = (name, detail, actions) =>
  `<article class="card rowCard"><div><h3>${escape(name)}</h3><p class="hint multiline">${escape(detail)}</p></div><div class="actions">${actions}</div></article>`;

function api(path, method = "GET", body) {
  return request(`/api/admin/${path}`, {method, body, csrf}).catch(error => {
    if (error.status === 401 && csrf) showLogin();
    throw error;
  });
}

function showLogin() {
  csrf = null;
  renderId++;
  if (dialog.open) dialog.close();
  $("#adminShell").hidden = true;
  $("#logout").hidden = true;
  $(".adminNavToggle").hidden = true;
  $("#loginPanel").hidden = false;
}

function showDashboard(token) {
  csrf = token;
  $("#loginPanel").hidden = true;
  $("#adminShell").hidden = false;
  $("#logout").hidden = false;
  $(".adminNavToggle").hidden = false;
  render();
}

$("#loginForm").addEventListener("submit", async event => {
  event.preventDefault();
  const login = event.currentTarget;
  const button = login.querySelector("button");
  const status = login.querySelector(".message");
  button.disabled = true;
  writeStatus(status, "جارٍ تسجيل الدخول…");
  try {
    const data = await api("login", "POST", Object.fromEntries(new FormData(login)));
    login.reset();
    writeStatus(status, "");
    showDashboard(data.csrf_token);
  } catch (error) {
    writeStatus(status, error.status === 401 ? "اسم المستخدم أو كلمة المرور غير صحيحة."
      : error.status === 429 ? "انتظر دقيقة وحاول مرة ثانية." : "تعذّر تسجيل الدخول.", true);
  } finally {
    button.disabled = false;
  }
});

$("#logout").addEventListener("click", async () => {
  try {
    await api("logout", "POST");
    showLogin();
  } catch {
    if (csrf) writeStatus($("#adminStatus"), "تعذّر تسجيل الخروج. حاول مرة ثانية.", true);
  }
});

const navToggle = $(".adminNavToggle");
navToggle.addEventListener("click", () => {
  navToggle.setAttribute("aria-expanded", String($("#sidebar").classList.toggle("open")));
});
$("#sidebar nav").addEventListener("click", event => {
  const button = event.target.closest("[data-tab]");
  if (!button) return;
  tab = button.dataset.tab;
  pageOffset = 0;
  $("#sidebar").classList.remove("open");
  navToggle.setAttribute("aria-expanded", "false");
  render();
});

function openDialog(title, body, submit) {
  $("#dialogTitle").textContent = title;
  $("#dialogBody").innerHTML = body;
  const editor = $("#dialogBody form");
  if (editor && submit) {
    editor.onsubmit = async event => {
      event.preventDefault();
      const submitButton = editor.querySelector("[type=submit]");
      const status = editor.querySelector(".message");
      submitButton.disabled = true;
      writeStatus(status, "جارٍ الحفظ…");
      try {
        await submit(Object.fromEntries(new FormData(editor)));
        dialog.close();
        await render("تم الحفظ.");
      } catch (error) {
        writeStatus(status, error.status === 422 ? "راجع القيم المدخلة."
          : error.status === 409 ? "تغيّرت البيانات. حدّث الصفحة وحاول مرة ثانية."
          : error.message || "تعذّر الحفظ.", true);
      } finally {
        submitButton.disabled = false;
      }
    };
  }
  dialog.showModal();
}

const periodNames = {today: "اليوم", "7d": "آخر ٧ أيام", "30d": "آخر ٣٠ يوماً", custom: "فترة مخصصة"};
async function analytics() {
  const query = new URLSearchParams(period === "custom" && range ? {period, ...range} : {
    period: period === "custom" ? "today" : period,
  });
  const report = await api(`analytics?${query}`);
  const cells = item => [item.views, item.contact_clicks, item.call_clicks, item.whatsapp_clicks];
  const labels = ["المشاهدات", "إجمالي التواصل", "اتصال", "واتساب"];
  return `<div class="dashBar"><label>الفترة <select id="period" class="select">${options(periodNames, period)}</select></label></div>
    ${period === "custom" ? form(field("start", "من", range?.start, "date") + field("end", "إلى", range?.end, "date"), "عرض الفترة").replace("<form ", '<form id="customPeriod" ') : ""}
    <div class="metricGrid"><div class="card metric"><div>زيارات الموقع<strong>${report.site_visits}</strong></div></div>
    <div class="card metric"><div>نقرات جني<strong>${report.gini_clicks}</strong></div></div></div>
    <div class="dashBar"><h2>نشاط الأقسام</h2></div>
    <div class="tableBox"><table><thead><tr><th>القسم</th>${labels.map(label => `<th>${label}</th>`).join("")}</tr></thead>
    <tbody>${report.departments.map(item => `<tr><td>${escape(item.name)}</td>${cells(item).map(value => `<td>${value}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    <div class="compactStats">${report.departments.map(item => `<article class="card"><h3>${escape(item.name)}</h3><div class="statCells">${cells(item).map((value, i) => `<div>${labels[i]}<strong>${value}</strong></div>`).join("")}</div></article>`).join("")}</div>
    <p class="hint">النقرات تحسب ضغط الزر، والفترة بتوقيت بغداد.</p>`;
}

function orderControls(collection, rows, index) {
  const id = rows[index].id;
  return [-1, 1].map(delta => {
    const label = delta === -1 ? "تحريك للأعلى" : "تحريك للأسفل";
    return `<button class="btn out iconbtn" type="button" aria-label="${label}" data-order="${collection}" data-position="${index + delta}" data-id="${id}" ${rows[index + delta] ? "" : "disabled"}>${delta === -1 ? "↑" : "↓"}</button>`;
  }).join("");
}

let sortable = [];
let currentSettings;
async function settings() {
  const choices = `<nav class="subnav" aria-label="بيانات الموقع">${Object.entries(groups).map(([key, name]) =>
    `<button class="btn out" data-group="${key}" aria-pressed="${key === group}">${name}</button>`
  ).join("")}</nav>`;
  if (group === "departments" || group === "social") {
    const isDept = group === "departments";
    const collection = isDept ? "departments" : "social-accounts";
    const items = await api(collection);
    sortable = items;
    const buttons = `<div class="dashBar">${action(isDept ? "department" : "social", isDept ? "إضافة قسم" : "إضافة حساب", "", "primary")}</div>`;
    const listed = items.map((item, index) => row(
      isDept ? item.name : item.label,
      isDept ? item.call_number : `${item.custom_platform || platforms[item.platform]} · ${item.visible ? "ظاهر" : "مخفي"}`,
      orderControls(collection, items, index) + action(isDept ? "department" : "social", "تعديل", item.id)
    )).join("");
    return choices + buttons + (listed || empty("ماكو عناصر حالياً."));
  }
  const config = await api("site");
  currentSettings = config;
  if (group === "gini") return choices + `<div class="settingForm card" data-site-editor="gini">${form(field("gini_url", "رابط المتجر على جني", config.gini_url, "url", true, 'dir="ltr"'))}</div>`;
  if (group === "warranty") return choices + warrantyEditor(config);
  return choices + locationEditor(config);
}

function warrantyItem(item = {title: "", body: ""}) {
  return `<article class="card" data-warranty-item>${field("title", "عنوان البند", item.title, "text", true, 'maxlength="120"')}
    ${area("body", "تفاصيل الضمان", item.body, 4000)}${action("remove-item", "إزالة البند")}</article>`;
}

function warrantyEditor(config) {
  return `<div class="settingForm card" data-site-editor="warranty">${form(
    field("warranty_heading", "عنوان الضمان", config.warranty_heading, "text", true, 'maxlength="120"')
    + `<div class="editorList" id="warrantyItems">${config.warranty_items.map(warrantyItem).join("")}</div>`
    + `<div>${action("add-warranty", "إضافة بند")}</div>`
  )}</div>`;
}

function hoursRow(day, existing, exception = false) {
  const state = !existing ? "unset" : existing.opens_at ? "open" : "closed";
  const choices = exception ? {open: "دوام خاص", closed: "مغلق"} : {unset: "غير محدد", open: "دوام", closed: "مغلق"};
  const label = exception ? field("date", "التاريخ", existing?.date, "date") : `<strong>${days[day]}</strong>`;
  return `<article class="card" ${exception ? "data-exception" : `data-weekday="${day}"`}>
    ${label}${select("state", "الحالة", choices, exception && state === "unset" ? "closed" : state)}
    <div class="two" data-hours ${state !== "open" ? "hidden" : ""}>
      ${field("opens_at", "يفتح", existing?.opens_at, "time", false)}
      ${field("closes_at", "يغلق", existing?.closes_at, "time", false)}
    </div>${exception ? action("remove-item", "إزالة الاستثناء") : ""}</article>`;
}

function locationEditor(config) {
  const body = field("address", "العنوان", config.address, "text", true, 'maxlength="120"')
    + `<div class="two">${field("latitude", "خط العرض", config.map_pin?.latitude, "number", false, 'step="any" min="-90" max="90"')}
    ${field("longitude", "خط الطول", config.map_pin?.longitude, "number", false, 'step="any" min="-180" max="180"')}</div>
    <div>${action("preview-map", "معاينة الدبوس")}</div><div class="mapPreview"></div>
    <h3>الدوام الأسبوعي</h3><div class="editorList">${days.map((_, i) => hoursRow(i, config.weekly_hours.find(day => day.weekday === i))).join("")}</div>
    <h3>استثناءات الدوام</h3><div class="editorList" id="exceptions">${config.hours_exceptions.map(item => hoursRow(null, item, true)).join("")}</div>
    <div>${action("add-exception", "إضافة استثناء")}</div>`;
  return `<div class="settingForm card" data-site-editor="location">${form(body)}</div>`;
}

function pagination(length) {
  return `<div class="actions">${pageOffset ? action("prev-page", "السابق") : ""}${length === 50 ? action("next-page", "التالي") : ""}</div>`;
}

async function questions() {
  const incoming = questionList === "incoming";
  const rows = await api(`${incoming ? "questions" : "faq"}?offset=${pageOffset}`);
  const choices = `<div class="subnav">${action("question-list", "الواردة", "incoming", incoming ? "primary" : "out")}${action("question-list", "المنشورة", "published", incoming ? "out" : "primary")}</div>`;
  return choices + (rows.map(item => row(item.question,
    formatDate.format(new Date(incoming ? item.created_at : item.updated_at)),
    action("review", incoming ? "مراجعة" : "تعديل الجواب", incoming ? item.id : item.question_id)
  )).join("") || empty("ماكو أسئلة ضمن هذه القائمة.")) + pagination(rows.length);
}

function feedbackLabels(kind) {
  return kind === "complaint" ? "شكوى" : "اقتراح";
}

async function feedback() {
  const query = new URLSearchParams({offset: pageOffset});
  if (feedbackKind) query.set("kind", feedbackKind);
  if (feedbackStatus) query.set("status", feedbackStatus);
  const rows = await api(`feedback?${query}`);
  return `<div class="dashBar">
    <label>نوع الرسالة <select id="feedbackKind" class="select">${options({"": "الكل", complaint: "شكوى", suggestion: "اقتراح"}, feedbackKind)}</select></label>
    <label>الحالة <select id="feedbackStatus" class="select">${options({"": "الكل", new: "جديدة", read: "مقروءة"}, feedbackStatus)}</select></label></div>`
    + (rows.map(item => row(feedbackLabels(item.kind) + (item.read_at ? " · مقروءة" : " · جديدة"),
      `${formatDate.format(new Date(item.created_at))}\n${item.excerpt}`, action("read-feedback", "فتح الرسالة", item.id)
    )).join("") || empty("ماكو رسائل ضمن هذه القائمة.")) + pagination(rows.length);
}

const views = {analytics, settings, questions, feedback};
async function render(message = "") {
  const id = ++renderId;
  const title = `<div class="dashTitle"><h1>${tabTitles[tab]}</h1></div>`;
  writeStatus($("#adminStatus"), message);
  document.querySelectorAll("[data-tab]").forEach(button => {
    const active = button.dataset.tab === tab;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  dash.innerHTML = title + empty("جارٍ التحميل…");
  try {
    const html = await views[tab]();
    if (id === renderId) dash.innerHTML = title + html;
  } catch {
    if (id === renderId) dash.innerHTML = title + empty("تعذّر تحميل البيانات.") + action("reload", "إعادة المحاولة");
  }
}

function departmentEditor(id) {
  const item = sortable.find(row => row.id === id);
  const body = field("name", "اسم القسم", item?.name, "text", true, 'maxlength="120"')
    + field("call_number", "رقم الاتصال", item?.call_number, "tel", true, 'dir="ltr" maxlength="32"')
    + field("whatsapp_number", "رقم واتساب", item?.whatsapp_number, "tel", true, 'dir="ltr" maxlength="32"')
    + area("description", "الوصف (اختياري)", item?.description, 4000, false);
  openDialog(item ? "تعديل قسم" : "إضافة قسم", form(body), fields => {
    fields.description = fields.description.trim() || null;
    return api(item ? `departments/${id}` : "departments", item ? "PATCH" : "POST", fields);
  });
}

function socialEditor(id) {
  const item = sortable.find(row => row.id === id);
  const body = select("platform", "المنصة", platforms, item?.platform || "instagram")
    + `<div id="customPlatform" ${item?.platform !== "other" ? "hidden" : ""}>${field("custom_platform", "اسم المنصة الأخرى", item?.custom_platform, "text", false, 'maxlength="64"')}</div>`
    + field("label", "الاسم الظاهر أو المعرّف", item?.label, "text", true, 'maxlength="120"')
    + field("url", "رابط الحساب", item?.url, "url", true, 'dir="ltr"')
    + `<label class="inputInline"><input type="checkbox" name="visible" ${item?.visible !== false ? "checked" : ""}>ظاهر للزوار</label>`;
  openDialog(item ? "تعديل حساب" : "إضافة حساب", form(body) + (item ? action("remove-social", "إزالة الحساب", id, "danger") : ""), fields => {
    fields.visible = Boolean(fields.visible);
    fields.custom_platform = fields.platform === "other" ? fields.custom_platform.trim() : null;
    return api(item ? `social-accounts/${id}` : "social-accounts", item ? "PUT" : "POST", fields);
  });
  $("#dialogBody [name=platform]").addEventListener("change", event => {
    const other = event.target.value === "other";
    $("#customPlatform").hidden = !other;
    $("#customPlatform input").required = other;
  });
  $("#customPlatform input").required = item?.platform === "other";
}

async function reviewQuestion(id) {
  const item = await api(`questions/${id}`);
  const body = `<p class="hint multiline">السؤال الأصلي\n${escape(item.original.question)}</p>`
    + area("question", "السؤال المنشور", item.faq?.question || item.original.question, 1000)
    + area("answer", "الجواب", item.faq?.answer, 4000);
  openDialog("مراجعة السؤال", form(body, "نشر ضمن الأسئلة الشائعة") + (
    item.faq?.published ? action("withdraw", "سحب النشر", id, "danger") : ""
  ), fields => api(`questions/${id}/faq`, "PUT", fields));
}

async function readFeedback(id) {
  const item = await api(`feedback/${id}/read`, "PATCH");
  await render();
  const safeNumber = item.contact_number?.replace(/[^+0-9]/g, "");
  openDialog(feedbackLabels(item.kind), `<p class="multiline">${escape(item.message)}</p>
    ${item.name ? `<p class="hint">${escape(item.name)}</p>` : ""}
    ${safeNumber ? `<p><a class="btn out" href="tel:${escape(safeNumber)}">اتصال بـ <bdi>${escape(safeNumber)}</bdi></a></p>` : ""}`);
}

async function handleAction(button) {
  const value = button.dataset.id;
  const id = Number(value);
  switch (button.dataset.action) {
    case "reload": return render();
    case "department": return departmentEditor(id);
    case "social": return socialEditor(id);
    case "review": return reviewQuestion(id);
    case "read-feedback": return readFeedback(id);
    case "question-list": questionList = value; pageOffset = 0; return render();
    case "prev-page": pageOffset = Math.max(0, pageOffset - 50); return render();
    case "next-page": pageOffset += 50; return render();
    case "add-warranty": return $("#warrantyItems").insertAdjacentHTML("beforeend", warrantyItem());
    case "add-exception": return $("#exceptions").insertAdjacentHTML("beforeend", hoursRow(null, null, true));
    case "remove-item": return button.closest("article").remove();
    case "preview-map": return previewMap(button.closest("form"));
    case "withdraw":
      await api(`questions/${id}/faq`, "DELETE");
      dialog.close();
      return render("تم سحب النشر.");
    case "remove-social": {
      const account = sortable.find(row => row.id === id);
      dialog.close();
      return openDialog("إزالة حساب التواصل", form(
        `<p class="multiline">${escape(account.label)} <bdi>${escape(account.url)}</bdi></p>`, "إزالة الحساب"
      ), () => api(`social-accounts/${id}`, "DELETE"));
    }
  }
}

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-group],[data-order],[data-action]");
  if (!button || !csrf || button.disabled) return;
  try {
    if (button.dataset.group) {
      group = button.dataset.group;
      await render();
    } else if (button.dataset.order) {
      const ids = sortable.map(row => row.id);
      const from = ids.indexOf(Number(button.dataset.id));
      const to = Number(button.dataset.position);
      [ids[from], ids[to]] = [ids[to], ids[from]];
      button.disabled = true;
      await api(`${button.dataset.order}/sort-order`, "PUT", {ids});
      await render("تم تحديث الترتيب.");
    } else {
      await handleAction(button);
    }
  } catch (error) {
    button.disabled = false;
    writeStatus(dialog.open ? $("#dialogBody .message") || $("#adminStatus") : $("#adminStatus"),
      error.message || "تعذّر إكمال الإجراء.", true);
  }
});

function pinFrom(formData) {
  const lat = formData.get("latitude");
  const lng = formData.get("longitude");
  if (lat === "" && lng === "") return null;
  if (lat === "" || lng === "" || Math.abs(Number(lat)) > 90 || Math.abs(Number(lng)) > 180) {
    throw new Error("أدخل خط العرض وخط الطول بقيم صحيحة.");
  }
  return {latitude: Number(lat), longitude: Number(lng)};
}

function previewMap(editor) {
  const point = pinFrom(new FormData(editor));
  if (!point) throw new Error("أدخل إحداثيات الدبوس أولاً.");
  const iframe = document.createElement("iframe");
  const query = new URLSearchParams({
    q: `${point.latitude},${point.longitude}`, z: 17, output: "embed", hl: "ar",
  });
  iframe.title = "معاينة دبوس موقع المتجر";
  iframe.src = `https://www.google.com/maps?${query}`;
  editor.querySelector(".mapPreview").replaceChildren(iframe);
}

function hourValues(item) {
  const open = item.querySelector("[name=state]").value === "open";
  return {
    opens_at: open ? item.querySelector("[name=opens_at]").value : null,
    closes_at: open ? item.querySelector("[name=closes_at]").value : null,
  };
}

function siteChanges(editor, type) {
  const result = {...currentSettings};
  const fields = new FormData(editor);
  if (type === "gini") result.gini_url = fields.get("gini_url");
  if (type === "warranty") {
    result.warranty_heading = fields.get("warranty_heading");
    result.warranty_items = [...editor.querySelectorAll("[data-warranty-item]")].map(item => ({
      title: item.querySelector("[name=title]").value, body: item.querySelector("[name=body]").value,
    }));
  }
  if (type === "location") {
    result.address = fields.get("address");
    result.map_pin = pinFrom(fields);
    result.weekly_hours = [...editor.querySelectorAll("[data-weekday]")]
      .filter(item => item.querySelector("[name=state]").value !== "unset").map(item => ({
        weekday: Number(item.dataset.weekday), ...hourValues(item),
      }));
    result.hours_exceptions = [...editor.querySelectorAll("[data-exception]")].map(item => ({
      date: item.querySelector("[name=date]").value, ...hourValues(item),
    }));
  }
  return result;
}

dash.addEventListener("change", event => {
  const field = event.target;
  if (field.id === "period") { period = field.value; render(); }
  if (field.id === "feedbackKind") { feedbackKind = field.value; pageOffset = 0; render(); }
  if (field.id === "feedbackStatus") { feedbackStatus = field.value; pageOffset = 0; render(); }
  if (field.name === "state") {
    const times = field.closest("article").querySelector("[data-hours]");
    const open = field.value === "open";
    times.hidden = !open;
    times.querySelectorAll("input").forEach(input => { input.required = open; });
  }
});

dash.addEventListener("submit", async event => {
  const editor = event.target;
  event.preventDefault();
  const status = editor.querySelector(".message");
  const button = editor.querySelector("[type=submit]");
  if (editor.id === "customPeriod") {
    const dates = Object.fromEntries(new FormData(editor));
    if (dates.start > dates.end) {
      writeStatus(status, "تاريخ البداية لازم يسبق النهاية.", true);
      return;
    }
    range = dates;
    await render();
    return;
  }
  const type = editor.closest("[data-site-editor]")?.dataset.siteEditor;
  if (!type) return;
  button.disabled = true;
  try {
    await api("site", "PUT", siteChanges(editor, type));
    await render("تم حفظ بيانات الموقع.");
  } catch (error) {
    writeStatus(status, error.status === 422 ? "راجع الحقول والمواعيد. كل يوم أو تاريخ ينضاف مرة وحدة."
      : error.message || "تعذّر الحفظ.", true);
  } finally {
    button.disabled = false;
  }
});

api("session").then(session => showDashboard(session.csrf_token)).catch(showLogin);
