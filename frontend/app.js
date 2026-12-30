"use strict";
const $ = (id) => document.getElementById(id);
const modal = new bootstrap.Modal($("dialog"));
const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const badge = (status) =>
  `<span class="pill ${esc(status)}">${esc(status)}</span>`;
const time = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-GB", { timeZone: "Asia/Kolkata" })
    : "—";
const btn = (label, action, id = "", primary = false) =>
  `<button type="button" class="btn btn-sm btn-${primary ? "primary" : "outline-secondary"}" data-act="${action}" data-id="${esc(id)}">${label}</button>`;
let page,
  queue,
  people,
  queries,
  releases,
  current,
  detail,
  revision = 0,
  busy = false;
const filters = {
  Worklist: ["pending", "queried", "accepted", "rejected"],
  Encounters: ["all", "open", "suggested", "queried", "coded", "final"],
  Queries: ["all", "open", "answered", "escalated", "closed"],
  Audit: [],
};
async function api(path, payload) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 90000);
  try {
    const res = await fetch("http://127.0.0.1:5000/api/v1/" + path, {
      signal: controller.signal,
      cache: "no-store",
      ...(payload
        ? {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          }
        : {}),
    });
    const data = await res.json();
    if (!res.ok)
      throw Error(res.status + " · " + (data.error || "Request failed"));
    return data;
  } finally {
    clearTimeout(timer);
  }
}
function warn(e) {
  const box = $("dialog").classList.contains("show") ? $("error") : $("notice");
  box.innerHTML =
    '<div class="alert alert-danger mt-2">' +
    esc(e.message) +
    "</div>";
  box.scrollIntoView({ block: "nearest" });
}
function table(columns, rows) {
  return rows.length
    ? `<div class="table-responsive"><table class="table"><thead><tr>${columns.map((c) => '<th scope="col">' + c + "</th>").join("")}</tr></thead><tbody>${rows.map((row) => "<tr>" + row.map((v, i) => "<td " + (i && columns[i] ? 'data-label="' + columns[i] + '"' : "") + ">" + v + "</td>").join("") + "</tr>").join("")}</tbody></table></div>`
    : '<p class="p-4 mb-0 text-center">No matching records.</p>';
}
async function load(reset = false) {
  clearTimeout(searchTimer);
  const token = ++revision;
  const [name, status] = location.hash.slice(1).split("/");
  page = Object.hasOwn(filters, name) ? name : "Worklist";
  if (reset) {
    $("title").textContent = page;
    $("search").value = "";
    $("filter").innerHTML = filters[page]
      .map(
        (f) =>
          `<option value="${f}">${f === "all" ? "All statuses" : f[0].toUpperCase() + f.slice(1)}</option>`,
      )
      .join("");
    if (filters[page].includes(status)) $("filter").value = status;
    $("filters").hidden = page === "Audit";
    document
      .querySelectorAll("#links a")
      .forEach((a) =>
        a.textContent === page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"),
      );
  }
  $("notice").textContent = "Loading records…";
  $("list").replaceChildren();
  $("totals").hidden = true;
  try {
    const [records, qs, pending, counts] = await Promise.all([
      api("encounters"),
      api("queries"),
      api("worklist?status=pending"),
      page === "Worklist" ? api("dashboard/counts") : null,
    ]);
    const more =
      page === "Worklist" && $("filter").value !== "pending"
        ? await api("worklist?status=" + $("filter").value)
        : pending;
    if (token !== revision) return;
    people = new Map(records.encounters.map((e) => [e.enc_id, e]));
    releases = records.releases;
    if (counts) {
      $("counts").innerHTML = [
        ["Code sets", counts.code_sets], ["Codes", counts.codes],
        ["Encounters", counts.encounters], ["Notes", counts.notes],
      ].map(([name, value]) =>
        `<div class="col-6 col-md-3"><div class="card p-3">${name}<strong>${Number(value).toLocaleString("en-US")}</strong></div></div>`
      ).join("");
      $("totals").hidden = false;
    }
    queries = qs;
    queue = more;
    $("notice").textContent = "";
    $("stats").innerHTML = [
      ["Encounters", people.size, "Encounters"],
      [
        "Pending suggestions",
        pending.reduce((n, r) => n + r.suggestion_count, 0),
        "Worklist",
      ],
      [
        "Open queries",
        qs.filter((q) => q.status === "open").length,
        "Queries/open",
      ],
      [
        "Advisor alerts",
        qs.filter((q) => q.status === "escalated").length,
        "Queries/escalated",
      ],
    ]
      .map(
        ([label, n, href]) =>
          `<a class="card" href="#${href}">${label}<b>${n}</b></a>`,
      )
      .join("");
    if (page === "Audit") {
      $("list").innerHTML =
        '<form id="audit" class="p-4"><label>Finalisation month (UTC)<input class="form-control my-2" required type="month" name="month" value="' +
        new Date().toISOString().slice(0, 7) +
        '"></label><button class="btn btn-primary">Get monthly audit</button><div id="report" class="mt-3"></div></form>';
    } else render();
  } catch (e) {
    if (token === revision) warn(e);
  }
}
function render() {
  if (!people || page === "Audit") return;
  const term = $("search").value.trim().toLowerCase();
  const matches = (r) =>
    [r.enc_id, people.get(r.enc_id)?.patient_ref, r.query_id].some((v) =>
      v?.toLowerCase().includes(term),
    ) &&
    (page === "Worklist" ||
      $("filter").value === "all" ||
      $("filter").value === r.status);
  const patient = (r) =>
    "<b>" +
    esc(people.get(r.enc_id)?.patient_ref) +
    "</b><small>" +
    esc(r.enc_id) +
    "</small>";
  const review = (r) => btn("Review", "open", r.enc_id, true);
  if (page === "Queries") {
    $("list").innerHTML = table(
      [
        "Patient / encounter",
        "Status",
        "Created (IST)",
        "Due (IST)",
        "Escalation (IST)",
        "Action",
      ],
      queries
        .filter(matches)
        .map((q) => [
          patient(q),
          badge(q.status),
          time(q.created_at),
          time(q.due_at),
          q.status === "escalated"
            ? time(q.escalated_at) +
              "<small>Overdue " +
              Math.max(
                0,
                Math.floor((Date.now() - Date.parse(q.due_at)) / 60000),
              ) +
              " min</small><small>Displayed " +
              time(new Date()) +
              "</small>"
            : time(q.escalated_at),
          review(q),
        ]),
    );
  } else if (page === "Encounters") {
    $("list").innerHTML = table(
      ["Patient / encounter", "Setting", "Service date", "Status", "Action"],
      [...people.values()]
        .filter(matches)
        .map((e) => [
          patient(e),
          esc(e.setting),
          esc(e.service_date),
          badge(e.status),
          review(e),
        ]),
    );
  } else {
    $("list").innerHTML = table(
      [
        "Patient / encounter",
        "Service date",
        "Suggestions",
        "Open queries",
        "Action",
      ],
      queue
        .filter(matches)
        .map((r) => [
          patient(r),
          esc(people.get(r.enc_id)?.service_date),
          r.suggestion_count,
          r.open_queries,
          review(r),
        ]),
    );
  }
}
function show(title, html) {
  $("heading").textContent = title;
  $("body").innerHTML = html;
  $("success").replaceChildren();
  $("error").replaceChildren();
  modal.show();
  $("body").parentElement.scrollTop = 0;
}
const submit = (label) =>
  '<button class="btn btn-primary">' + label + "</button>";
function create() {
  show(
    "New encounter",
    `<form id="new" class="row g-3">
  <label class="col-sm-6">Patient reference<input class="form-control" name="patient_ref" required maxlength="100" pattern=".*\\S.*"></label>
  <label class="col-sm-6">Setting<select name="setting" class="form-select"><option>inpatient</option><option>outpatient</option></select></label>
  <label class="col-sm-6">Date of service<input class="form-control" name="dos" required type="date"></label>
  <label class="col-sm-6">Discharge date<input class="form-control" name="discharge_date" required type="date"></label>
  <label class="col-sm-6">Initial DRG (optional)<input class="form-control" name="initial_drg_code" pattern="[0-9]{3}" placeholder="Three digits"></label>
  <label>Physician note<textarea class="form-control" name="note" rows="4" required></textarea></label>
  <div>${submit("Create encounter")} ${btn("Use sample encounter", "example")}</div></form>`,
  );
  const f = $("new").elements;
  f.setting.onchange = () => {
    f.discharge_date.disabled = f.initial_drg_code.disabled =
      f.setting.value === "outpatient";
  };
}
function covers(release, date) {
  return release.start <= date && (!release.end || date <= release.end);
}
function validCode(s) {
  return releases.some(r => r.id === s.release && covers(r, current.service_date));
}
function deadline(q) {
  const hours = (Date.parse(q.due_at) - Date.parse(q.created_at)) / 3600000;
  return Math.abs(hours - 48) < 0.001 ? "48-hour deadline" : "Check deadline";
}
function canFinalise() {
  return current.status === "coded" && detail.queries.every(q => q.status === "closed")
    && detail.suggestions.every(s => ["accepted", "rejected"].includes(s.status))
    && accepted().some(s => s.type === "dx") && accepted().every(validCode);
}
function displayReview() {
  const final = ["final", "grouped"].includes(current.status);
  const unresolved = detail.queries.some((q) => q.status !== "closed");
  const rows = detail.suggestions.map((s) => {
    const valid = s.confidence >= 0.8 || (!unresolved && detail.queries.some(q => q.status === "closed"));
    const eligible = valid && validCode(s);
    const actions = final
      ? ""
      : s.status === "queried" && !unresolved
        ? btn("Return to review", "review", s.sugg_id)
        : s.status === "pending"
          ? (eligible ? btn("Accept", "accept", s.sugg_id, true) : "<small>Check release or resolve a query before accepting.</small>") +
            btn("Reject", "reject", s.sugg_id)
          : "";
    return [
      esc(s.code) + "<small>" + esc(s.release) + "</small>",
      Math.round(s.confidence * 1000) / 10 + "%",
      esc(s.sentence) + " · " + esc(s.evidence),
      badge(s.status) + actions,
    ];
  });
  const blocks = detail.queries
    .map((q) => {
      const info = queries.find((x) => x.query_id === q.query_id) || {};
      const options = q.options
        .map((o) => "<option>" + esc(o) + "</option>")
        .join("");
      return `<article>${badge(q.status)} <b>${esc(q.question)}</b>
      <small class="d-block">Due ${time(info?.due_at)} IST · ${deadline(info)}</small>
      ${q.response ? "Answer · " + esc(q.response) : ""}
      ${q.status === "open" ? `<form class="reply" data-id="${esc(q.query_id)}"><label>Clinician ID<input class="form-control" name="clinician_id" required></label><label>Response<select class="form-select" required name="response"><option value="">Select response</option>${options}</select></label>${submit("Record response")}</form>` : ""}
      ${["answered", "escalated"].includes(q.status) ? btn("Close as " + (q.status === "answered" ? "coder" : "physician advisor"), "close", q.query_id, true) : ""}</article>`;
    })
    .join("");
  show(
    current.patient_ref,
    `${badge(current.status)} · ${esc(current.setting)} · ${esc(current.service_date)}
    <small class="d-block">${esc(current.enc_id)}</small>
    <label class="mt-2">Reviewer ID<input class="form-control" id="actor" placeholder="Enter reviewer ID"></label>
    <h3>Code suggestions</h3>${rows.length ? table(["Code", "Confidence", "Evidence", "Decision"], rows) : final ? "" : btn("Generate suggestions", "suggest", "", true)}
    <h3>Clinician queries</h3>${blocks || "<p>No queries.</p>"}
    ${final ? "" : `<details><summary>New clinician query</summary><form id="ask"><label>Question<input class="form-control" required name="question"></label><label>Options (one per line)<textarea class="form-control" name="options" required></textarea></label>${submit("Create query")}</form></details>`}
    <hr>${unresolved ? "Finalisation blocked until all queries are closed." : ""}
    ${canFinalise() ? btn("Review final codes", "codes", "", true) : ""}
    ${detail.drg ? "DRG " + esc(detail.drg.code) + " · " + esc(detail.drg.version) : final && current.setting === "inpatient" ? btn("Group final codes", "group", "", true) : ""}`,
  );
}
const accepted = () =>
  detail.suggestions.filter((s) => s.status === "accepted");
const actor = () => {
  const id = $("actor").value.trim();
  if (!id) throw Error("Enter a reviewer ID");
  return id;
};
async function openReview(id) {
  const data = await api("encounters/" + id + "/review");
  current = people.get(id);
  detail = data;
  displayReview();
}
function success(message) {
  $("success").textContent = message;
  $("success").scrollIntoView({block: "nearest"});
}
async function update(path, payload = {}) {
  const [, target, operation] = path.split("/");
  const code = detail.suggestions.find(s => s.sugg_id === target)?.code;
  const actions = {
    suggest: ["Generate suggestions", "Suggestions generated"],
    queries: ["Create a clinician query with a 48-hour deadline", "Query created"],
    review: [`Return ${code} to review`, "Suggestion returned to review"],
    response: [`Record response “${payload.response}”`, "Response recorded"],
    close: [`Close query as ${payload.reviewer_role?.replace("_", " ")}`, "Query closed"],
    finalise: [`Finalise with ${payload.codes?.map(c => c.code).join(", ")}`, "Encounter finalised"],
    group: ["Group final codes", "DRG grouping complete"],
    decision: payload.decision === "accept"
      ? [`Accept ${code}`, `${code} accepted`] : [`Reject ${code}`, `${code} rejected`],
  };
  const [prompt, message] = actions[operation];
  if (!window.confirm(prompt + " for " + current.patient_ref + "?")) return;
  await api(path, payload);
  const id = current.enc_id;
  await load();
  await openReview(id);
  success(message + ".");
}
async function action({ act, id }) {
  if (act === "open") return openReview(id);
  if (act === "example") {
    const f = $("new").elements;
    f.patient_ref.value = "DEMO-" + Date.now();
    f.setting.value = "inpatient";
    f.setting.onchange();
    f.dos.value = "2025-06-03";
    f.discharge_date.value = "2025-06-05";
    f.initial_drg_code.value = "392";
    f.note.value =
      "Diagnosis: Acute appendicitis with localized peritonitis, without perforation or gangrene. Procedure: Resection of Appendix, Percutaneous Endoscopic Approach.";
    return;
  }
  if (act === "back") return displayReview();
  if (act === "codes") {
    const options = accepted()
      .filter((s) => s.type === "dx")
      .map((s) => "<option>" + esc(s.code) + "</option>")
      .join("");
    const poas = accepted()
      .filter((s) => s.type === "dx" && current.setting === "inpatient")
      .map(
        (s) =>
          `<label>POA for ${esc(s.code)}<select name="${esc(s.sugg_id)}" class="form-select" required><option value="">Select</option><option>Y</option><option>N</option><option>U</option><option>W</option></select></label>`,
      )
      .join("");
    return show(
      "Finalise encounter",
      `<form id="finish"><p>Accepted codes · ${accepted()
        .map((s) => esc(s.code))
        .join(
          ", ",
        )}</p><label>Principal diagnosis<select name="principal" class="form-select" required><option value="">Select</option>${options}</select></label>${poas}${submit("Finalise encounter")}${btn("Back", "back")}</form>`,
    );
  }
  if (act === "close") {
    const role =
      detail.queries.find((q) => q.query_id === id).status === "answered"
        ? "coder"
        : "physician_advisor";
    return update("queries/" + id + "/close", {
      reviewer_id: actor(),
      reviewer_role: role,
    });
  }
  if (["accept", "reject", "review"].includes(act)) {
    return update(
      "suggestions/" + id + (act === "review" ? "/review" : "/decision"),
      { coder_id: actor(), decision: act },
    );
  }
  return update("encounters/" + current.enc_id + "/" + act);
}
async function send(form) {
  const fields = Object.fromEntries(new FormData(form));
  if (form.id === "new") {
    if (
      !releases.some(
        (r) => r.system === "ICD-10-CM" && covers(r, fields.dos),
      )
    )
      throw Error("No loaded diagnosis release for that date");
    if (fields.discharge_date && fields.discharge_date < fields.dos)
      throw Error("Discharge precedes service date");
    if (!fields.note.trim()) throw Error("Enter a clinical note");
    fields.notes = [{ author_role: "physician", text: fields.note.trim() }];
    delete fields.note;
    if (!fields.initial_drg_code) delete fields.initial_drg_code;
    if (!window.confirm("Create encounter for " + fields.patient_ref + "?")) return;
    const { enc_id } = await api("encounters", fields);
    await load();
    await openReview(enc_id);
    return success("Encounter created.");
  }
  if (form.id === "audit") {
    const [year, month] = fields.month.split("-");
    const report = await api("audit/monthly?year=" + year + "&month=" + month);
    $("report").innerHTML =
      table(
        ["Total", "Evaluated", "Eligible", "Sample", "Selected"],
        [
          [
            report.total_encounters,
            report.evaluated_encounters,
            report.eligible_encounters,
            report.sample_percentage + "%",
            report.selected_count,
          ],
        ],
      ) +
      '<p class="mt-3">Selected encounter IDs · ' +
      esc(report.selected_ids.join(", ") || "None") +
      "</p>";
    return;
  }
  if (form.id === "ask") {
    if (!fields.question.trim()) throw Error("Enter a question");
    fields.options = fields.options
      .split("\n")
      .map((x) => x.trim())
      .filter(Boolean);
    if (new Set(fields.options).size < 2)
      throw Error("Enter two distinct options");
    return update("encounters/" + current.enc_id + "/queries", fields);
  }
  if (form.id === "finish") {
    if (!canFinalise()) throw Error("Review pending codes, dates and queries first.");
    const ordered = accepted().sort(
      (a, b) =>
        Number(b.code === fields.principal) -
        Number(a.code === fields.principal),
    );
    const codes = ordered.map((s, i) => ({
      code: s.code,
      type: s.type,
      seq: i + 1,
      is_principal: i === 0,
      poa: fields[s.sugg_id] || null,
    }));
    return update("encounters/" + current.enc_id + "/finalise", { codes });
  }
  return update("queries/" + form.dataset.id + "/response", fields);
}
async function run(fn) {
  if (busy) return;
  busy = true;
  $("error").textContent = "";
  $("dialog").setAttribute("aria-busy", "true");
  $("dialog").focus();
  $("body").inert = true;
  $("heading").textContent =
    $("heading").textContent.replace(/ · Saving…$/, "") + " · Saving…";
  try {
    await fn();
  } catch (e) {
    warn(e);
  } finally {
    busy = false;
    $("body").inert = false;
    $("heading").textContent = $("heading").textContent.replace(
      / · Saving…$/,
      "",
    );
    $("dialog").removeAttribute("aria-busy");
  }
}
document.addEventListener("submit", (event) => {
  event.preventDefault();
  run(() => send(event.target));
});
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-act]");
  if (button) run(() => action(button.dataset));
});
$("dialog").addEventListener("hide.bs.modal", (e) => {
  if (busy) e.preventDefault();
});
$("dialog").addEventListener("hidden.bs.modal", () => $("main").focus());
let searchTimer;
$("search").oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(render, 300);
};
$("create").onclick = () => {
  if (!busy) create();
};
$("refresh").onclick = () => load();
$("filter").onchange = () => load();
document.querySelector('a[href="#main"]').onclick = event => {
  event.preventDefault();
  $("main").focus();
};
window.onhashchange = () => load(true);
setInterval(() => {
  if (
    page === "Queries" &&
    !busy &&
    !document.hidden &&
    !$("dialog").classList.contains("show")
  )
    load();
}, 30000);
load(true);
