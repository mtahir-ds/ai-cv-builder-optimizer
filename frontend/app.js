// Frontend logic. The server owns all state; we keep only the session id and redraw from each reply.
// User and AI text is always inserted with textContent, never as HTML, so it cannot run scripts.

const $ = (selector) => document.querySelector(selector);
const SCREENS = { interviewing: "#screen-interview", review: "#screen-review", completed: "#screen-results" };
let session = null;   // the latest reply from the server

/** Create an element with text and children. */
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function showError(message) {
  $("#error").textContent = message || "";
  $("#error").hidden = !message;
}

/** One place for every request: busy state, error messages and retry of failed steps. */
async function api(path, options = {}) {
  showError("");
  $("#busy").hidden = false;
  document.querySelectorAll("button").forEach((b) => (b.disabled = true));
  try {
    const response = await fetch(`/api${path}`, options);
    if (response.status === 204) return null;
    const body = await response.json();
    if (!response.ok) {
      // keep the session id so "stalled" sessions can be resumed
      if (body.error.session_id) remember(body.error.session_id);
      throw new Error(body.error.message);
    }
    return body;
  } finally {
    $("#busy").hidden = true;
    document.querySelectorAll("button").forEach((b) => (b.disabled = false));
  }
}

const json = (data) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
const remember = (id) => sessionStorage.setItem("session", id);   // survives a page refresh

/** Run an action; if a step failed on the server, offer to retry it. */
async function run(action) {
  try {
    const result = await action();
    if (result) render(result);
  } catch (error) {
    showError(error.message);
    const id = sessionStorage.getItem("session");
    if (!id) return;
    const state = await fetch(`/api/sessions/${id}`).then((r) => (r.ok ? r.json() : null));
    if (state?.status === "stalled") {
      $("#error").append(" ", el("button", { type: "button", textContent: "Retry",
        onclick: () => run(() => api(`/sessions/${id}/retry`, { method: "POST" })) }));
    }
  }
}

function render(data) {
  const previous = session?.status;
  session = data;
  remember(data.session_id);
  $("#screen-start").hidden = true;
  $("#delete-btn").hidden = false;
  Object.entries(SCREENS).forEach(([status, id]) => ($(id).hidden = status !== data.status));
  if (data.status === "interviewing") renderInterview(data);
  if (data.status === "review" && previous !== "review") renderReview(data.profile);
  if (data.status === "completed") renderResults(data);
  renderActivity(data);
}

function renderInterview(data) {
  $("#gaps").replaceChildren(...data.assessments.map((a) =>
    el("li", { className: a.status, textContent: `${a.requirement} (${a.status})` })));
  $("#score-before").textContent = data.ats?.before ? `ATS score of your current CV: ${data.ats.before.score}/100` : "";
  const chat = $("#chat");
  chat.append(el("div", { className: "msg agent", textContent: data.question.question }));
  chat.scrollTop = chat.scrollHeight;
  $("#counter").textContent = `Question ${data.question.number} of max ${data.max_questions}`;
  $("#answer").focus();
}

/* ---------- Review screen ---------- */
function field(label, name, value) {
  return el("label", { textContent: label }, el("input", { name, value: value || "" }));
}

function removeButton(row) {
  return el("button", { type: "button", className: "secondary", textContent: "Remove", onclick: () => row.remove() });
}

const originText = (source) => !source ? "added by you" :
  { cv: `from your CV (${source.location})`, interview: `from interview ${source.location}`, edit: "edited by you" }[source.origin];

function entryRow(entry) {
  const row = el("div", { className: "item" });
  const kind = el("select", { name: "kind" }, ...["experience", "education", "certification", "project"]
    .map((k) => el("option", { value: k, textContent: k })));
  kind.value = entry.kind;
  row.dataset.id = entry.id;
  row.append(el("div", { className: "grid" }, el("label", { textContent: "Type" }, kind),
    field("Title / degree", "title", entry.title), field("Employer / school", "organization", entry.organization),
    field("Start", "start", entry.start), field("End", "end", entry.end)),
    el("div", { className: "row" }, el("span", { className: "origin", textContent: `${entry.id}: ${originText(entry.source)}` }), removeButton(row)));
  return row;
}

function factRow(fact) {
  const row = el("div", { className: "item" });
  const category = el("select", { name: "category" }, ...["skill", "responsibility", "achievement", "other"]
    .map((c) => el("option", { value: c, textContent: c })));
  category.value = fact.category;
  const owner = el("select", { name: "entry_id" }, el("option", { value: "", textContent: "(general)" }),
    ...[...document.querySelectorAll("#entries .item")].map((e) =>
      el("option", { value: e.dataset.id, textContent: `${e.dataset.id} ${e.querySelector("[name=title]").value}` })));
  owner.value = fact.entry_id || "";
  row.dataset.id = fact.id;
  row.append(field("Fact", "text", fact.text),
    el("div", { className: "row" }, category, owner,
      el("span", { className: "origin", textContent: originText(fact.source) }), removeButton(row)));
  return row;
}

function renderReview(profile) {
  ["full_name", "email", "phone", "location"].forEach((key) => ($(`#p-${key}`).value = profile[key] || ""));
  $("#entries").replaceChildren(...profile.entries.map(entryRow));
  $("#facts").replaceChildren(...profile.facts.map(factRow));
}

/** Next free id like E3 or F12 for rows the user adds. */
function nextId(prefix, container) {
  const used = [...document.querySelectorAll(`${container} .item`)].map((r) => Number(r.dataset.id.slice(1)));
  return prefix + (Math.max(0, ...used) + 1);
}

function collectProfile() {
  const values = (row) => Object.fromEntries([...row.querySelectorAll("[name]")].map((i) => [i.name, i.value.trim() || null]));
  const rows = (container) => [...document.querySelectorAll(`${container} .item`)].map((r) => ({ id: r.dataset.id, ...values(r) }));
  return {
    ...Object.fromEntries(["full_name", "email", "phone", "location"].map((k) => [k, $(`#p-${k}`).value.trim() || null])),
    links: session.profile.links,
    entries: rows("#entries").filter((e) => e.title),
    facts: rows("#facts").filter((f) => f.text),
  };
}

/* ---------- Results screen ---------- */
/** Same order and headings as the PDF and DOCX. */
function renderPreview(cv) {
  const headings = { summary: "Summary", skills: "Skills", experience: "Experience", projects: "Projects", education: "Education", certification: "Certifications" };
  const kinds = { experience: "experience", projects: "project", education: "education", certification: "certification" };
  const line = (className, textContent) => el("div", { className, textContent });
  const blocks = [line("name", cv.full_name || ""), line("contact", cv.contact.join(" | "))];
  cv.section_order.forEach((section) => {
    let body = [];
    if (section === "summary" && cv.summary) body = [line("text", cv.summary)];
    else if (section === "skills" && cv.skills.length) body = [line("text", cv.skills.join(", "))];
    else body = cv.entries.filter((e) => e.kind === kinds[section]).flatMap((e) => [
      line("entry", [e.title, e.organization].filter(Boolean).join(" - ")),
      line("dates", [e.start, e.end].filter(Boolean).join(" - ")),
      ...e.bullets.map((b) => line("bullet", b))]);
    if (body.length) blocks.push(line("heading", headings[section]), ...body);
  });
  $("#preview").replaceChildren(...blocks);
}

function updateLinks() {
  const template = $("#template").value;
  const base = `/api/sessions/${session.session_id}/files`;
  $("#pdf-link").href = `${base}/pdf?template=${template}`;
  $("#docx-link").href = `${base}/docx?template=${template}`;
  $("#preview").className = `preview ${template}`;
}

function renderResults(data) {
  renderPreview(data.document);
  updateLinks();
  $("#fit").textContent = `${data.fit.message} (${data.fit.covered} of ${data.fit.total} must-haves)` +
    (data.fit.missing.length ? ` Missing: ${data.fit.missing.join(", ")}.` : "");
  const { before, after } = data.ats;
  $("#score").textContent = before ? `${before.score} → ${after.score} / 100` : `${after.score} / 100`;
  $("#breakdown").textContent = Object.entries(after.breakdown).map(([k, v]) => `${k}: ${v}`).join("  ·  ");
  const chips = (list) => list.map((k) => el("span", { textContent: k }));
  $("#matched").replaceChildren(...chips(after.matched));
  $("#missing").replaceChildren(...chips(after.missing));
  $("#changes-card").hidden = data.path !== "optimize";
  $("#changes").replaceChildren(...data.changes.map((c) => el("div", { className: "item" },
    el("strong", { textContent: c.type }),
    el("div", { className: "diff" }, el("div", { className: "before", textContent: c.before || "(new)" }),
      el("div", { className: "after", textContent: c.after || "(not used)" })),
    el("div", { className: "hint", textContent: c.reason }))));
  if (!data.changes.length) $("#changes").textContent = "Your wording was already a good fit.";
}

function renderActivity(data) {
  $("#activity-card").hidden = false;
  $("#activity").replaceChildren(...data.activity.map((a) => el("li", { className: a.detail.startsWith("rejected") ? "rejected" : "" },
    el("strong", { textContent: `${a.agent}: ` }), a.detail)));
  $("#checks-box").hidden = !data.checks.length;
  $("#checks").replaceChildren(...data.checks.map((c) => el("li", { className: c.supported ? "" : "rejected",
    textContent: `${c.supported ? "Supported" : "Rejected"} (${c.checked_by}): ${c.text} — ${c.reason}` })));
}

/* ---------- Events ---------- */
document.querySelectorAll("[name=path]").forEach((radio) =>
  radio.addEventListener("change", () => ($("#cv-field").hidden = radio.value !== "optimize")));

$("#start-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = new FormData();
  const optimize = $("[name=path]:checked").value === "optimize";
  if (optimize && !$("#cv-file").files[0]) return showError("Please choose your CV file.");
  form.append("job_description", $("#jd").value);
  if ($("#jd-file").files[0]) form.append("jd_file", $("#jd-file").files[0]);
  if (optimize) form.append("cv_file", $("#cv-file").files[0]);
  $("#chat").replaceChildren();
  run(() => api("/sessions", { method: "POST", body: form }));
});

function sendAnswer(finish) {
  const answer = $("#answer").value.trim();
  if (!finish && !answer) return showError("Please type an answer.");
  run(async () => {
    const result = await api(`/sessions/${session.session_id}/answers`, json({ answer, finish }));
    if (!finish) $("#chat").append(el("div", { className: "msg user", textContent: answer }));
    $("#answer").value = "";   // cleared only on success, so nothing is lost on an error
    return result;
  });
}
$("#answer-form").addEventListener("submit", (event) => { event.preventDefault(); sendAnswer(false); });
$("#finish-btn").addEventListener("click", () => sendAnswer(true));
$("#add-entry").addEventListener("click", () => $("#entries").append(entryRow({ id: nextId("E", "#entries"), kind: "experience" })));
$("#add-fact").addEventListener("click", () => $("#facts").append(factRow({ id: nextId("F", "#facts"), category: "skill" })));
$("#review-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(() => api(`/sessions/${session.session_id}/generate`, json({ profile: collectProfile() })));
});
$("#template").addEventListener("change", updateLinks);

function reset() {
  sessionStorage.removeItem("session");
  location.reload();
}
$("#restart-btn").addEventListener("click", reset);
$("#delete-btn").addEventListener("click", () => run(async () => {
  await api(`/sessions/${sessionStorage.getItem("session")}`, { method: "DELETE" });
  reset();
}));

// after a page refresh, pick up the same session
const saved = sessionStorage.getItem("session");
if (saved) run(() => api(`/sessions/${saved}`)).then(() => { if (!session) sessionStorage.removeItem("session"); });
