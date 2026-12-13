"use strict";

const workspace = document.querySelector("#workspace");
const sectionName = document.querySelector("#section-name");
const menu = document.querySelector("#menu-toggle");
const sidebarContent = document.querySelector("#sidebar-content");
const routeNames = {
  overview: "Overview",
  notices: "Notifications",
  assessment: "Profile & assessment",
  evidence: "Evidence & amendments",
  verification: "Research status",
  approval: "Approval desk",
};
const windows = {
  OPEN: ["Open in demo", "open"],
  BEFORE_OPEN: ["Upcoming in demo", "future"],
  CLOSED: ["Closed in demo", "closed"],
  OPENING_TIME_UNSPECIFIED: ["Opening time unknown", "warn"],
  UNKNOWN: ["Schedule unverified", "warn"],
};
const outcomes = {
  PASS: ["Meets demo check", "pass"],
  FAIL: ["Outside demo rule", "fail"],
  UNKNOWN: ["Needs evidence", "warn"],
};
const labels = {
  original: "Original notice",
  revision: "Age corrigendum",
  compare: "Compare both editions",
};
const citationLabels = {
  "age-rev": "Revised age band",
  age: "Original age band",
  window: "Application window",
  qualification: "Minimum qualification",
  review: "Document review",
};
const categories = {
  OPEN: "Open vacancy",
  RESERVED: "Reserved group · reserved vacancy",
  RESERVED_OPEN: "Reserved group · open vacancy",
};
const awardOptions = {"by-cutoff": "Awarded by the cutoff", "after-cutoff": "Awarded after the cutoff"};
const formState = new Map();
const completedResults = new Map();
const filters = {query: "", track: "", availability: ""};
let catalog;
let routeRun = 0;

function el(tag, attributes, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes || {})) {
    if (value !== null && value !== undefined && value !== false) {
      element.setAttribute(key, value === true ? "" : value);
    }
  }
  for (const child of children.flat(Infinity)) {
    if (child !== null && child !== undefined && child !== false) element.append(child);
  }
  return element;
}

function action(text, route, extra = "") {
  return el("a", {href: "#" + route, class: "button " + extra}, text);
}

function link(text, route, attrs = {}) {
  return el("a", {href: "#" + route, class: "text-link", ...attrs}, text);
}

function badge(text, tone = "") {
  return el("span", {class: "badge " + tone}, text);
}

function header(title, description, marker) {
  return el("header", {class: "page-head"},
    marker && badge(marker, "future"),
    el("h1", {class: "title-small", tabindex: "-1"}, title),
    el("p", null, description));
}

function noticeById(id) {
  return catalog.notices.find((notice) => notice.id === id);
}

function dateLabel(value) {
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  }).format(new Date(value.slice(0, 10) + "T00:00:00Z"));
}

function fixtureDate() {
  return dateLabel(catalog.as_of) + ", " + catalog.as_of.slice(11, 16) + " IST";
}

function citationLabel(id) {
  const suffix = Object.keys(citationLabels).find((key) => id.endsWith("-" + key));
  return citationLabels[suffix] || "Demonstration clause";
}

async function request(path, options) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch("/api/demo/" + path, {...options, signal: controller.signal});
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      const detail = typeof problem.detail === "string" ? problem.detail : "Try again in the local demo.";
      throw new Error(detail);
    }
    return await response.json();
  } catch (error) {
    if (controller.signal.aborted) throw new Error("The local demo took too long to respond. Try again.");
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

function validDemoChecks(checks, notice, edition) {
  const expected = {
    age: notice.editions.find((item) => item.id === edition)?.age_citation,
    qualification: notice.id + "-qualification",
    "document-review": notice.id + "-review",
  };
  return Array.isArray(checks) && checks.length === Object.keys(expected).length &&
    new Set(checks.map((row) => row?.id)).size === checks.length && checks.every((row) =>
      row && Object.hasOwn(expected, row.id) &&
      Object.hasOwn(outcomes, row.outcome) &&
      typeof row.requirement === "string" && typeof row.explanation === "string" &&
      Number.isInteger(row.version) && row.version > 0 && typeof row.fixture_checked === "boolean" &&
      Array.isArray(row.citations) && row.citations.length === 1 &&
      row.citations[0] === expected[row.id] && Object.hasOwn(notice.citation_refs, row.citations[0]));
}

function checkAssessment(report, profile, notice) {
  const selected = profile.edition === "compare" ? ["original", "revision"] : [profile.edition];
  if (report?.mode !== "SYNTHETIC" || report.notice !== profile.notice ||
      report.as_of !== catalog.as_of || report.decision !== "NEEDS_VERIFICATION" ||
      report.production_authorized !== false || !Array.isArray(report.versions) ||
      report.versions.length !== selected.length || report.versions.some((result, index) =>
        result?.edition !== selected[index] || !Object.hasOwn(windows, result.availability) ||
        !validDemoChecks(result.checks, notice, result.edition))) {
    throw new Error("The response did not match this synthetic assessment and was withheld.");
  }
}

function noticeCard(notice) {
  const icons = {"Rail operations": "↔", Engineering: "◇", Administration: "▤"};
  return el("article", {class: "notice-card"},
    el("div", {class: "card-top"},
      el("span", {class: "notice-icon " + notice.track.toLowerCase(), "aria-hidden": "true"}, icons[notice.track]),
      badge(...windows[notice.availability])),
    el("div", null, el("h3", {class: "notice-heading"}, notice.title),
      el("p", {class: "issuer"}, notice.issuer + " · " + notice.code)),
    el("p", {class: "description"}, notice.summary),
    el("p", {class: "notice-dates"},
      "Simulated application dates · " + dateLabel(notice.opens_on) + " – " + dateLabel(notice.closes_on)),
    el("div", {class: "notice-foot"},
      badge("Fictional notice"),
      link("Open assessment →", "assessment/" + notice.id, {"aria-label": "Open assessment for " + notice.title})));
}

function metric(icon, number, title) {
  return el("div", {class: "metric"}, el("span", {class: "metric-icon", "aria-hidden": "true"}, icon),
    el("div", null, el("strong", null, number), el("span", null, title)));
}

function overviewPage() {
  const heroLines = () => ["", "short", "tiny"].map((size) => el("span", {class: "hero-line " + size}));
  const verification = el("div", {class: "metric-grid", "aria-label": "Workspace summary"},
    metric("▤", String(catalog.notices.length), "Fictional notifications"),
    metric("◇", "—", "Open research requirements"),
    metric("▣", "0", "Official approvals"));
  request("verification").then((result) => {
    verification.children[1].replaceWith(metric("◇", String(result.open_material), "Open research requirements"));
  }).catch(() => {
    verification.children[1].replaceWith(metric("◇", "—", "Research status unavailable"));
  });
  return [
    el("section", {class: "hero"},
      el("div", {class: "hero-copy"},
        el("h1", {tabindex: "-1"}, "Recruitment eligibility workspace"),
        el("p", null, "Explore a fictional hiring notice, assess a simulated profile, and trace each check to its source clause."),
        el("div", {class: "actions"}, action("Browse notifications →", "notices", "light"),
          action("View research status", "verification", "hero-outline"))),
      el("div", {class: "hero-detail", "aria-hidden": "true"},
        el("div", {class: "hero-orbit"}),
        el("div", {class: "hero-file"}, heroLines()),
        el("div", {class: "hero-file front"},
          el("div", {class: "hero-file-label"}, "DEMO CLAUSE", el("i", null, "§ 2")),
          heroLines()))),
    verification,
    el("div", {class: "section-head"},
      el("div", null, el("h2", null, "Demo notifications"),
        el("p", null, "Three fictional notices at the same comparison date.")),
      link("Search notifications →", "notices")),
    el("div", {class: "notice-grid"}, catalog.notices.map(noticeCard)),
  ];
}

function dropdown(id, value, options) {
  return el("select", {id, name: id}, options.map(([key, title]) =>
    el("option", {value: key, selected: String(value ?? "") === String(key)}, title)));
}

function field(title, control, extra = "") {
  return el("label", {class: "field " + extra, for: control.id}, title, control);
}

function selectField(id, title, value, options, extra = "") {
  const control = dropdown(id, value, options);
  return [field(title, control, extra), control];
}

function noticesPage() {
  const grid = el("div", {class: "notice-grid"});
  const count = el("p", {class: "result-count", role: "status"});
  const query = el("input", {
    id: "notice-query", type: "search", autocomplete: "off", maxlength: "100",
    placeholder: "Search title, issuer or code",
  });
  query.value = filters.query;
  const tracks = [...new Set(catalog.notices.map((notice) => notice.track))];
  const [trackField, track] = selectField("notice-track", "Recruitment type", filters.track,
    [["", "All types"], ...tracks.map((value) => [value, value])]);
  const [windowField, availability] = selectField("notice-window", "Application availability", filters.availability,
    [["", "All windows"], ...Object.entries(windows).map(([key, window]) => [key, window[0]])]);

  function clearFilters() {
    query.value = track.value = availability.value = "";
    update();
    query.focus();
  }
  const toolbarReset = el("button", {class: "button secondary", type: "button"}, "Clear filters");
  toolbarReset.addEventListener("click", clearFilters);
  function update() {
    filters.query = query.value;
    filters.track = track.value;
    filters.availability = availability.value;
    const pattern = filters.query.trim().toLowerCase();
    const found = catalog.notices.filter((notice) =>
      [notice.title, notice.issuer, notice.track, notice.code].join(" ").toLowerCase().includes(pattern) &&
      (!filters.track || filters.track === notice.track) &&
      (!filters.availability || filters.availability === notice.availability));
    count.textContent = found.length + (found.length === 1 ? " notification" : " notifications");
    toolbarReset.hidden = !found.length || !(pattern || filters.track || filters.availability);
    grid.className = found.length ? "notice-grid" : "";
    const reset = el("button", {class: "button secondary", type: "button"}, "Clear filters");
    reset.addEventListener("click", clearFilters);
    grid.replaceChildren(...(found.length ? found.map(noticeCard) : [
      el("div", {class: "panel empty"}, el("h2", null, "No matching notifications"),
        el("p", null, "Try a different title, issuer, recruitment type or window."), reset),
    ]));
  }

  query.addEventListener("input", update);
  track.addEventListener("change", update);
  availability.addEventListener("change", update);
  update();
  return [header("Recruitment notifications", "Application windows are simulated as of " + fixtureDate() + ".", "Fictional catalogue"),
    el("div", {class: "panel filters"}, field("Search notifications", query, "search"), trackField, windowField),
    el("div", {class: "filter-bar"}, count, toolbarReset), grid];
}

function scopePicker(notice, section) {
  const [label, select] = selectField(section + "-scope", "Demonstration notice", notice.id,
    catalog.notices.map((item) => [item.id, item.title]));
  select.addEventListener("change", () => { location.hash = section + "/" + select.value; });
  return label;
}

function findingExplanation(row) {
  if (row.id === "document-review") {
    return "Original documents and post-specific evidence still require human review.";
  }
  if (row.outcome === "UNKNOWN") {
    if (row.id === "age") return "A simulated age and vacancy category are needed to compare age bands.";
    if (row.id === "qualification") return "A simulated qualification and its award timing are needed.";
  }
  return row.explanation;
}

function findings(report, notice) {
  const ageComparison = report.versions.length > 1 && el("div", {class: "age-comparison", "aria-label": "Age comparison"},
    ...report.versions.map((version) => {
      const finding = version.checks.find((row) => row.id === "age");
      return el("span", null, labels[version.edition], badge(...outcomes[finding.outcome]));
    }));
  const versionCards = report.versions.map((version) => el("article", {class: "result-version"},
    el("h3", null, labels[version.edition]),
    el("p", {class: "muted spaced"},
      "Application availability · " + windows[version.availability][0] + " · " + fixtureDate()),
    el("ul", {class: "findings"}, version.checks.map((row) =>
      el("li", null,
        el("div", {class: "finding-head"}, el("strong", null, row.requirement), badge(...outcomes[row.outcome])),
        el("p", null, findingExplanation(row)),
        el("div", {class: "source-links"},
          ...row.citations.map((citation) => link(citationLabel(citation) + " ↗", "evidence/" + notice.id + "/" + citation)),
          badge("Rule v" + row.version),
          badge(row.fixture_checked ? "Fixture citation checked" : "Unresolved requirement", row.fixture_checked ? "" : "warn")))))));
  return [
    el("div", {class: "panel"},
      el("div", {class: "result-summary"}, el("h2", {id: "assessment-results-heading", tabindex: "-1"}, "Assessment results"), badge("Needs verification", "warn")),
      el("p", {class: "help"}, "These fictional rule comparisons do not authorize an application or certify eligibility."),
      ageComparison),
    ...versionCards,
  ];
}

function assessmentPage(notice) {
  const viewRun = routeRun;
  const startingPreset = {infrastructure: "boundary", "public-records": "missing"}[notice.id] || "review";
  const current = formState.get(notice.id) || {
    ...catalog.presets[startingPreset], preset: startingPreset, edition: notice.editions.length > 1 ? "compare" : "original",
  };
  const result = el("section", {class: "stack", "aria-label": "Assessment results", "aria-live": "polite"});
  const placeholder = () => el("div", {class: "panel empty"}, el("h2", null, "Run a simulated profile"),
    el("p", null, "Rule outcomes, source clauses and unresolved requirements will appear here."));
  result.append(placeholder());
  const form = el("form", {class: "panel", "aria-labelledby": "simulated-profile"});
  form.append(el("h2", {id: "simulated-profile"}, "Synthetic candidate profile"),
    el("p", {class: "help intro-form"}, "Choose simulated facts. This form accepts no name, identity record or upload."), scopePicker(notice, "assessment"));
  const [presetField, preset] = selectField("profile-preset", "Example profile", current.preset,
    [["custom", "Custom simulated profile"], ...Object.entries(catalog.presets).map(([id, row]) => [id, row.title])], "wide");
  const [ageField, age] = selectField("profile-age", "Age at cutoff", current.age,
    [["", "Not provided"], ...catalog.ages.map((value) => [value, value + " years"])]);
  const [categoryField, category] = selectField("profile-category", "Vacancy category", current.category,
    [["", "Not provided"], ...Object.entries(categories)]);
  const [qualificationField, qualification] = selectField("profile-qualification", "Qualification", current.qualification,
    [["", "Not provided"], ...Object.entries(catalog.qualifications)], "wide");
  const [awardField, award] = selectField("profile-award", "Award timing", current.award,
    [["", "Not provided"], ...Object.entries(awardOptions)]);
  const editionOptions = notice.editions.map((edition) => [edition.id, labels[edition.id]]);
  if (editionOptions.length > 1) editionOptions.unshift(["compare", labels.compare]);
  const [editionField, edition] = selectField("profile-edition", "Notice edition", current.edition, editionOptions);
  const submit = el("button", {class: "button", type: "submit"}, "Run demo assessment");
  const fields = el("div", {class: "form-fields"}, presetField, ageField, categoryField, qualificationField, awardField, editionField);
  form.append(fields, el("p", {class: "hint"}, "Age cutoff: " + dateLabel(notice.age_reference) + ". Simulated snapshot: " + fixtureDate() + "."),
    el("div", {class: "actions form-actions"}, submit, link("Browse source clauses", "evidence/" + notice.id)));

  function syncAward() {
    award.disabled = !qualification.value;
    if (award.disabled) award.value = "";
  }
  function profile() {
    return {notice: notice.id, edition: edition.value, age: age.value ? Number(age.value) : null,
      category: category.value || null, qualification: qualification.value || null, award: award.value || null};
  }

  let submission = 0;
  function invalidate() {
    submission += 1;
    completedResults.delete(notice.id);
    submit.disabled = false;
    result.removeAttribute("aria-busy");
    result.replaceChildren(placeholder());
    formState.set(notice.id, {...profile(), preset: preset.value});
  }
  syncAward();
  const previous = completedResults.get(notice.id);
  if (previous?.key === JSON.stringify(profile())) {
    result.replaceChildren(...findings(previous.report, notice));
  }
  preset.addEventListener("change", () => {
    const sample = catalog.presets[preset.value];
    if (sample) {
      age.value = sample.age ?? "";
      category.value = sample.category ?? "";
      qualification.value = sample.qualification ?? "";
      award.value = sample.award ?? "";
    }
    syncAward();
    invalidate();
  });
  for (const control of [age, category, qualification, award]) {
    control.addEventListener("change", () => {
      preset.value = "custom";
      syncAward();
      invalidate();
    });
  }
  edition.addEventListener("change", invalidate);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const run = ++submission;
    const data = profile();
    completedResults.delete(notice.id);
    formState.set(notice.id, {...data, preset: preset.value});
    const status = el("p", {role: "status", tabindex: "-1"}, "Running demonstration checks…");
    const hadFocus = document.activeElement === submit;
    submit.disabled = true;
    result.setAttribute("aria-busy", "true");
    result.replaceChildren(status);
    if (hadFocus) status.focus({preventScroll: true});
    try {
      const report = await request("assessment", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
      });
      checkAssessment(report, data, notice);
      if (run === submission && viewRun === routeRun) {
        const transferFocus = document.activeElement === status;
        result.replaceChildren(...findings(report, notice));
        completedResults.set(notice.id, {key: JSON.stringify(data), report});
        if (transferFocus) result.querySelector("h2").focus();
      }
    } catch (error) {
      if (run === submission && viewRun === routeRun) {
        const transferFocus = document.activeElement === status;
        const alert = el("p", {class: "callout error", role: "alert", tabindex: "-1"},
          "Assessment could not run. " + error.message);
        result.replaceChildren(alert);
        if (transferFocus) alert.focus();
      }
    } finally {
      if (run === submission) {
        submit.disabled = false;
        result.removeAttribute("aria-busy");
      }
    }
  });
  return [header(notice.title, notice.issuer + " · " + notice.code, "Synthetic assessment"),
    el("div", {class: "split"}, form, result)];
}

function editionTimeline(notice) {
  return el("section", {class: "panel"}, el("h2", null, "Amendment timeline"),
    el("ol", {class: "timeline"}, notice.editions.map((edition) => el("li", null,
      el("small", null, dateLabel(edition.date)),
      el("strong", null, edition.title), el("p", null, edition.change),
      link("Inspect age clause →", "evidence/" + notice.id + "/" + edition.age_citation)))),
    notice.editions.length === 1 && el("p", {class: "help"}, "This fictional notice has no amendments."));
}

async function evidencePage(notice, citation) {
  const selected = citation || notice.editions[0].age_citation;
  let pane;
  if (!Object.hasOwn(notice.citation_refs, selected)) {
    pane = el("section", {class: "panel empty"}, el("h2", null, "Citation unavailable"),
      el("p", null, "Choose a citation belonging to this fictional notice."));
  } else {
    try {
      const info = await request("sources/" + encodeURIComponent(selected));
      const expected = notice.citation_refs[selected];
      if (info?.mode !== "SYNTHETIC" || info.id !== selected || info.notice !== notice.id ||
          Object.entries(expected).some(([key, value]) => info[key] !== value) ||
          typeof info.excerpt !== "string") {
        throw new Error("The response did not match this synthetic citation and was withheld.");
      }
      pane = el("section", {class: "panel"},
        el("div", {class: "row-between"}, el("h2", {id: "active-citation", tabindex: "-1"}, citationLabel(info.id)), badge(info.status, info.status === "Fixture checked" ? "pass" : "warn")),
        el("dl", {class: "citation-meta"},
          el("div", null, el("dt", null, "Document"), el("dd", null, info.document)),
          el("div", null, el("dt", null, "Citation"), el("dd", null, "Fixture p. " + info.page + " · " + info.locator)),
          el("div", null, el("dt", null, "Notice edition"), el("dd", null, labels[info.edition])),
          el("div", null, el("dt", null, "Document version"), el("dd", null, String(info.document_version))),
          el("div", null, el("dt", null, "Document ID"), el("dd", null, info.document_id)),
          el("div", null, el("dt", null, "Provenance"), el("dd", null, "Fictional notice excerpt"))),
        el("blockquote", null, info.excerpt),
        el("p", {class: "help"}, "Page and clause numbers refer to this synthetic fixture. No official PDF is served."));
    } catch (error) {
      const retry = el("button", {class: "button secondary", type: "button"}, "Retry citation");
      retry.addEventListener("click", () => {
        workspace.focus({preventScroll: true});
        render(true, true);
      });
      pane = el("section", {class: "panel"},
        el("h2", {id: "active-citation", tabindex: "-1"}, "Citation could not load"),
        el("p", {class: "callout error spaced", role: "alert"}, error.message),
        retry);
    }
  }
  return [header("Evidence & amendments", "Inspect the clause used for a demonstration comparison and see what a revision changes.", "Synthetic sources"),
    el("div", {class: "split"},
      el("div", {class: "stack"}, el("section", {class: "panel"},
        el("h2", null, "Source clauses"), scopePicker(notice, "evidence"),
        el("ul", {class: "citation-list"}, notice.citations.map((id) => el("li", null,
          link(citationLabel(id), "evidence/" + notice.id + "/" + id, {"aria-current": id === selected ? "true" : null}))))),
      editionTimeline(notice)),
      el("div", {class: "stack"}, pane, action("Return to assessment", "assessment/" + notice.id + "/results", "secondary")))];
}

async function verificationPage() {
  const checks = await request("verification");
  const gates = [
    ["RRB source custody", String(checks.rrb_pdf_count) + " of 2 PDFs admitted"],
    ["Official rule and proof approval", String(checks.official_approvals) + " genuine approvals"],
    ["Human holdout validation", String(checks.human_holdouts) + " frozen, unanswered cases"],
    ["Unseen generalization", checks.sealed_experiment],
    ["Production authorization", checks.production],
  ];
  return [header("Research & verification", "Historical Phase 3F research results from " + dateLabel(checks.verified_on) + ".", "Pinned verification record"),
    el("div", {class: "metric-grid spaced"},
      metric("✓", String(checks.tests), "Phase 3F tests passed"),
      metric("◫", String(checks.reconciled_citations), "Reconciled citations"),
      metric("◇", String(checks.open_material), "Open material requirements")),
    el("div", {class: "split"}, el("section", {class: "panel"}, el("h2", null, "Approval gates"),
      el("dl", {class: "gate-list"}, gates.map(([name, status]) => el("div", null, el("dt", null, name), el("dd", null, badge(status, "warn")))))),
    el("section", {class: "panel"}, el("h2", null, "Reproducible research"),
      el("p", {class: "help spaced"}, checks.development_scenarios + " development scenarios and " +
        checks.historical_clauses + " historical clauses are documented in this baseline."),
      el("p", {class: "help spaced"}, "Phase 3F baseline ", el("code", {class: "hash"}, checks.baseline)),
      el("p", {class: "callout warning"}, "These checks establish software behavior. Official eligibility and human validation require separate evidence.")))];
}

async function approvalPage() {
  const approval = await request("approval");
  const queue = el("section", {class: "panel"}, el("h2", null, "Demonstration review queue"),
    el("ul", {class: "approval-list"}, catalog.notices.map((notice) =>
      el("li", null, el("div", {class: "row-between"}, el("strong", null, notice.title), badge("Review required", "warn")),
        link("Inspect document clause →", "evidence/" + notice.id + "/" + notice.id + "-review",
          {"aria-label": "Inspect document clause for " + notice.title})))));
  return [header("Rule approval desk", "Inspect the requirements an authorized reviewer must satisfy before approving a rule.", "Read-only administration"),
    el("div", {class: "split"}, queue, el("section", {class: "panel"},
      el("h2", null, "Approval requirements"),
      el("ol", {class: "number-list"}, approval.requirements.map((requirement) => el("li", null, requirement))),
      el("p", {class: "callout warning spaced"}, "Production approval is unavailable in this demonstration."),
      el("button", {class: "button", type: "button", disabled: true}, "Approve rule")))];
}

function closeMenu() {
  sidebarContent.classList.remove("is-open");
  menu.setAttribute("aria-expanded", "false");
}

function errorPanel(message) {
  const retry = el("button", {class: "button secondary", type: "button"}, "Retry");
  retry.addEventListener("click", () => render(true));
  return el("section", {class: "panel empty"}, el("h1", {tabindex: "-1", class: "title-small"}, "Workspace unavailable"),
    el("p", {role: "alert"}, message), retry, action("Overview", "overview", "secondary"));
}

async function render(focus = false, focusCitation = false) {
  const run = ++routeRun;
  closeMenu();
  const [section, scope, citation] = (location.hash.slice(1) || "overview").split("/");
  sectionName.textContent = Object.hasOwn(routeNames, section) ? routeNames[section] : "Page unavailable";
  document.title = sectionName.textContent + " · NiyuktiLens";
  for (const item of document.querySelectorAll("[data-section]")) {
    if (item.dataset.section === section) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  workspace.setAttribute("aria-busy", "true");
  workspace.replaceChildren(el("p", {role: "status"}, "Loading workspace…"));
  try {
    catalog ??= await request("catalog");
    const notice = scope ? noticeById(scope) : catalog.notices[0];
    let view;
    switch (section) {
      case "overview": view = overviewPage(); break;
      case "notices": view = noticesPage(); break;
      case "assessment": view = notice && assessmentPage(notice); break;
      case "evidence": view = notice && await evidencePage(notice, citation); break;
      case "verification": view = await verificationPage(); break;
      case "approval": view = await approvalPage(); break;
      default: view = null;
    }
    if (run !== routeRun) return;
    workspace.replaceChildren(...(view || [el("div", {class: "panel empty"},
      el("h1", {tabindex: "-1", class: "title-small"}, "Page unavailable"),
      el("p", null, "Choose a notification from the demonstration catalogue."),
      action("Browse notifications", "notices"))]));
  } catch (error) {
    if (run !== routeRun) return;
    workspace.replaceChildren(errorPanel(error.message));
  } finally {
    if (run === routeRun) {
      workspace.removeAttribute("aria-busy");
      if (focus) {
        const resultHeading = section === "assessment" && citation === "results" &&
          workspace.querySelector("#assessment-results-heading");
        const citationHeading = section === "evidence" && focusCitation &&
          workspace.querySelector("#active-citation");
        if (resultHeading || citationHeading) (resultHeading || citationHeading).focus();
        else {
          workspace.querySelector("h1")?.focus({preventScroll: true});
          window.scrollTo(0, 0);
        }
      }
    }
  }
}

menu.addEventListener("click", () => {
  const opened = sidebarContent.classList.toggle("is-open");
  menu.setAttribute("aria-expanded", String(opened));
});
sidebarContent.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    closeMenu();
    menu.focus();
  }
});
for (const item of document.querySelectorAll(".nav a")) {
  item.addEventListener("click", () => {
    if (item.hash === location.hash && menu.getAttribute("aria-expanded") === "true") {
      closeMenu();
      menu.focus();
    }
  });
}
document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  workspace.focus();
});
window.addEventListener("hashchange", () => render(true));
render();
