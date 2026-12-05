"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  projects: [], projectCursor: null, project: null, filter: "", search: "",
  cursors: [null], next: null, tasks: [], selected: null, view: 0, detail: 0,
  loadingView: null, loadingDetail: null, renderedTask: null, renderedDetail: null,
};
const labels = { queued: "대기", running: "실행 중", completed: "완료", failed: "실패", cancelled: "취소" };
const number = new Intl.NumberFormat("ko-KR");
const date = new Intl.DateTimeFormat("ko-KR", {
  month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false,
});
const metrics = Array.from($("metrics").querySelectorAll("button"));
const POLL_INTERVAL_MS = 3000;
let pollTimer;
let pollController;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function statusPill(status) {
  const label = element("span", null, "pill " + status);
  const dot = element("i", null, "dot " + status);
  dot.setAttribute("aria-hidden", "true");
  label.append(dot, labels[status] ?? status);
  return label;
}

function dateLabel(value) {
  const time = element("time", date.format(new Date(value)));
  time.dateTime = value;
  time.title = value;
  return time;
}

async function api(path, payload, signal) {
  const options = { cache: "no-store", signal };
  if (payload !== undefined) {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(payload);
  }
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body.detail;
    const message = typeof detail === "string" ? detail : detail?.[0]?.msg;
    throw new Error(message ?? ("API 요청 실패 (" + response.status + ")"));
  }
  return response.json();
}

function notice(message, error = false) {
  const node = $("notice");
  node.textContent = message;
  node.hidden = !message;
  node.classList.toggle("error", error);
}

function renderProjects() {
  const picker = $("project-picker");
  const options = state.projects.map((project) => {
    const option = element("option", project.name);
    option.value = project.id;
    return option;
  });
  if (!options.length) options.push(element("option", "등록된 프로젝트 없음"));
  picker.replaceChildren(...options);
  if (state.project) picker.value = state.project.id;
  picker.disabled = !state.projects.length;
  $("more-projects").hidden = !state.projectCursor;
}

async function loadProjects(append = false) {
  const query = new URLSearchParams({ limit: "30" });
  if (append && state.projectCursor) query.set("cursor", state.projectCursor);
  const page = await api("/projects?" + query);
  const collected = append ? [...state.projects, ...page.items] : page.items;
  if (state.project && !collected.some((item) => item.id === state.project.id)) {
    collected.push(state.project);
  }
  state.projects = [...new Map(collected.map((item) => [item.id, item])).values()];
  state.projectCursor = page.next_cursor;
  renderProjects();
}

function taskFilters() {
  const query = new URLSearchParams();
  if (state.filter) query.set("status", state.filter);
  if (state.search) query.set("q", state.search);
  return query;
}

function renderMetrics(summary) {
  for (const button of metrics) {
    const status = button.dataset.status;
    button.disabled = !state.project;
    button.setAttribute("aria-pressed", String(status === state.filter));
    const value = button.querySelector("strong");
    const count = summary ? number.format(summary[status || "total"]) : "—";
    if (value.textContent !== count) value.textContent = count;
  }
  const filter = labels[state.filter] ?? "전체";
  $("task-filter").textContent = state.search ? filter + " · " + state.search : filter;
  const download = $("export-tasks");
  download.hidden = !state.project;
  if (state.project) {
    const query = taskFilters().toString();
    const path = "/projects/" + state.project.id + "/tasks/export";
    download.href = query ? path + "?" + query : path;
  }
}

function renderRows() {
  const rows = $("task-rows");
  const focusedId = rows.contains(document.activeElement) ? document.activeElement.dataset.taskId : null;
  let focused;
  rows.replaceChildren();
  for (const task of state.tasks) {
    const row = element("tr");
    row.classList.toggle("selected", task.id === state.selected);
    const title = element("button", task.title, "row-action");
    title.type = "button";
    title.dataset.taskId = task.id;
    if (task.id === focusedId) focused = title;
    title.setAttribute("aria-pressed", String(task.id === state.selected));
    title.addEventListener("click", () => selectTask(task.id));
    const values = [
      element("td"), element("td"),
      element("td", number.format(task.attempt_count), "attempt"),
      element("td", null, "timing"),
    ];
    values[0].append(title);
    values[1].append(statusPill(task.status));
    values[3].append(dateLabel(task.updated_at));
    row.append(...values);
    rows.append(row);
  }
  focused?.focus({ preventScroll: true });
  const empty = $("task-empty");
  empty.hidden = state.tasks.length > 0;
  if (!state.project) empty.textContent = "프로젝트를 등록해 작업을 시작하세요.";
  else if (state.search) empty.textContent = "검색 조건과 일치하는 작업이 없습니다.";
  else if (state.filter) empty.textContent = "이 상태의 작업이 없습니다.";
  else empty.textContent = "아직 등록된 작업이 없습니다.";
  renderPager();
}

function renderPager() {
  $("previous-page").disabled = state.cursors.length === 1;
  $("next-page").disabled = !state.next;
  $("page-number").textContent = state.cursors.length + "페이지";
}

function markSelected() {
  for (let index = 0; index < state.tasks.length; index += 1) {
    const row = $("task-rows").children[index];
    const selected = state.tasks[index].id === state.selected;
    row.classList.toggle("selected", selected);
    row.querySelector("button").setAttribute("aria-pressed", String(selected));
  }
}

function showRecords(title, entries, emptyText, createRecord) {
  const section = element("section");
  section.append(element("h3", title));
  if (!entries.length) {
    section.append(element("p", emptyText, "empty"));
    return section;
  }
  const list = element("ol", null, "records");
  for (const data of entries) list.append(createRecord(data));
  section.append(list);
  return section;
}

function dataLabSummary(result) {
  const metrics = result.metrics;
  const display = (value) => Number.isFinite(value) ? value.toFixed(3) : "—";
  const summary = element("div", null, "data-lab-result");
  summary.append(
    element("strong", "Student Performance"),
    element("p", "중앙값 모델 · MAE " + display(metrics?.median_mae) + " / RMSE " + display(metrics?.median_rmse)),
    element("p", "Ridge 모델 · MAE " + display(metrics?.ridge_mae) + " / RMSE " + display(metrics?.ridge_rmse)),
    element("p", "MLflow Run · " + result.mlflow_run_id, "mono"),
    element("p", result.artifact + " · SHA-256 " + result.artifact_sha256, "mono"),
  );
  return summary;
}

function ohouseSummary(result) {
  const summary = element("div", null, "data-lab-result");
  summary.append(
    element("strong", "여름집 사양 검사 통과"),
    element("p", result.basis === "assumed" ? "가정 치수 기반" : "제공 치수 기반"),
    element("p", "마루 깊이 " + result.veranda_depth_mm + " mm · 처마 돌출 " + result.eave_projection_mm + " mm"),
    element("p", "단면 X " + result.section_x_mm + " mm · 카메라 " + result.lens_mm + " mm"),
    element("p", "입력 SHA-256 · " + result.source_sha256, "mono"),
  );
  return summary;
}

function developmentResult(run) {
  const report = run.result;
  const view = element("div", null, "development-review");
  view.append(element("p", report.checks_passed ? "오프라인 테스트 통과" : "오프라인 테스트 실패", "record-meta"));
  view.append(element("p", "기준 커밋 · " + report.base_commit.slice(0, 12), "mono record-meta"));
  view.append(element("p", report.summary));
  if (report.files.length) view.append(element("p", report.files.join(" · "), "mono record-meta"));
  const patch = element("details");
  patch.append(element("summary", "변경 사항 보기"), element("pre", report.patch || "변경 사항 없음"));
  view.append(patch);
  const tests = element("details");
  tests.append(element("summary", "테스트 결과 보기"), element("pre", report.check_output));
  view.append(tests);
  if (report.review) {
    view.append(element("p", (report.review.decision === "approved" ? "승인 기록됨" : "수정 요청 기록됨") +
      (report.review.note ? " · " + report.review.note : ""), "record-meta"));
    return view;
  }
  const note = element("textarea");
  note.setAttribute("aria-label", "검토 메모");
  note.placeholder = "검토 메모 (선택)";
  note.maxLength = 1000;
  const actions = element("div", null, "dialog-actions");
  for (const [decision, label] of [["approved", "검토 승인"], ["changes_requested", "수정 요청"]]) {
    const button = element("button", label);
    button.type = "button";
    button.disabled = decision === "approved" && (!report.checks_passed || !report.patch);
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await api("/development/runs/" + run.id + "/review", { decision, note: note.value.trim() });
        notice("검토 결과를 기록했습니다.");
        await loadWorkspace(state.selected, { keepSelection: true });
      } catch (error) {
        notice(error.message, true);
        button.disabled = false;
      }
    });
    actions.append(button);
  }
  view.append(note, actions);
  return view;
}

function runRecord(run) {
  const item = element("li");
  const info = element("div", null, "record-line");
  const order = element("span", "시도 " + run.attempt, "record-meta");
  const start = dateLabel(run.started_at);
  start.className = "record-meta";
  info.append(order, statusPill(run.status), start);
  item.append(info);
  if (run.error != null || run.result != null) {
    const details = element("details");
    details.dataset.runId = run.id;
    const name = run.error != null ? "오류 보기" : "결과 보기";
    details.append(element("summary", name));
    if (run.result?.kind === "development" && run.error == null) details.append(developmentResult(run));
    else if (run.result?.kind === "data_lab" && run.error == null) details.append(dataLabSummary(run.result));
    else if (run.result?.kind === "tedoori_ohouse" && run.error == null) details.append(ohouseSummary(run.result));
    else if (run.result?.kind === "tekken_replay" && run.error == null) {
      details.append(element("p", "녹화 파일 · " + run.result.recording, "record-meta"));
      if (/^[A-Za-z0-9_-]{11}$/.test(run.result.youtube_video_id ?? "")) {
        const video = element("a", "YouTube 비공개 영상 열기", "download-link");
        video.href = "https://www.youtube.com/watch?v=" + run.result.youtube_video_id;
        video.target = "_blank";
        video.rel = "noopener";
        details.append(video);
      }
    }
    else details.append(element("pre", run.error ?? JSON.stringify(run.result, null, 2)));
    item.append(details);
  }
  return item;
}

function eventRecord(event) {
  const item = element("li", null, "record-line");
  const time = dateLabel(event.created_at);
  time.className = "record-meta";
  item.append(statusPill(event.status), time);
  return item;
}

function taskAction(task, action, { label, success, payload = {}, style = "primary" }) {
  const button = element("button", label, style);
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await api("/tasks/" + task.id + "/" + action, payload);
      notice(success);
    } catch (error) {
      notice(error.message, true);
    } finally {
      if (state.project?.id === task.project_id) {
        await loadWorkspace(state.selected, { keepSelection: true });
      }
      button.disabled = false;
    }
  });
  return button;
}

function renderDetail(task, runs, events) {
  const panel = $("task-detail");
  const openRuns = new Set(Array.from(panel.querySelectorAll("details[open]"), (node) => node.dataset.runId));
  const active = panel.contains(document.activeElement) ? document.activeElement : null;
  const focusedRun = active?.closest("details")?.dataset.runId;
  const body = element("div", null, "detail-content");
  const top = element("div", null, "detail-top");
  top.append(element("h3", task.title, "detail-title"), statusPill(task.status));
  body.append(top, element("p", task.id, "mono detail-meta"));
  if (task.required_capability === "data_lab") {
    body.append(element("p", task.status === "queued" ? "로컬 Data Lab Worker 대기 중" : "Data Science · Student Performance", "record-meta"));
  }
  if (task.required_capability === "tedoori_ohouse") {
    body.append(element("p", task.status === "queued" ? "로컬 오늘의집 Worker 대기 중" : "테두리 오늘의집 · 여름집 사양 검사", "record-meta"));
  }
  if (task.required_capability === "tekken_replay") {
    body.append(element("p", task.status === "queued" ? "Windows 녹화 Worker 대기 중" : "철권 8 · 리플레이 녹화", "record-meta"));
  }
  if (task.required_capability === "development") {
    const plan = element("details");
    plan.append(element("summary", "등록된 개발 계획"), element("pre", task.payload.plan));
    body.append(plan);
  }
  const last = runs.at(-1);
  if (task.status === "queued" || task.status === "running") {
    const label = task.status === "running" ? "실행 중 작업 취소" : "대기 작업 취소";
    body.append(taskAction(task, "cancel", {
      label, success: "작업을 취소했습니다.", style: "danger",
    }));
  }
  if (task.status === "failed" && last?.status === "failed") {
    if (last.attempt >= 3) {
      body.append(element("p", "시도 한도에 도달했습니다.", "record-meta"));
    } else {
      body.append(taskAction(task, "retry", {
        label: "이 작업 재시도", success: "재시도 요청을 접수했습니다.", payload: { run_id: last.id },
      }));
    }
  }
  body.append(
    showRecords("Run 실행 기록", runs.toReversed(), "실행 기록이 없습니다.", runRecord),
    showRecords("Event 상태 이력", events, "상태 이력이 없습니다.", eventRecord),
  );
  panel.replaceChildren(body);
  for (const details of panel.querySelectorAll("details")) {
    details.open = openRuns.has(details.dataset.runId);
    if (details.dataset.runId === focusedRun) details.querySelector("summary").focus({ preventScroll: true });
  }
}

async function selectTask(id, { background = false, signal } = {}) {
  if (id !== state.selected) {
    state.selected = id;
    markSelected();
  }
  const detail = ++state.detail;
  const panel = $("task-detail");
  if (id !== state.renderedTask || !id) {
    state.renderedTask = null;
    state.renderedDetail = null;
    const text = id ? "작업 이력을 불러오는 중입니다." : "목록에서 작업을 선택하세요.";
    if (!background) panel.replaceChildren(element("p", text, "empty"));
  }
  if (!id) return;

  state.loadingDetail = detail;
  try {
    const path = "/tasks/" + id;
    const [task, runs, events] = await Promise.all([
      api(path, undefined, signal),
      api(path + "/runs", undefined, signal),
      api(path + "/events", undefined, signal),
    ]);
    if (detail !== state.detail || signal?.aborted) return;
    const content = JSON.stringify([task, runs, events]);
    if (content !== state.renderedDetail) {
      renderDetail(task, runs, events);
      state.renderedTask = id;
      state.renderedDetail = content;
    }
  } catch (error) {
    if (detail === state.detail && !background) {
      if (state.renderedTask === id) notice(error.message, true);
      else panel.replaceChildren(element("p", error.message, "empty"));
    }
  } finally {
    if (state.loadingDetail === detail) state.loadingDetail = null;
  }
}

async function loadWorkspace(preferred = state.selected, {
  background = false, signal, keepSelection = false,
} = {}) {
  const view = ++state.view;
  const project = state.project;
  const selectionAtStart = state.selected;
  if (!project) {
    renderMetrics(null);
    renderRows();
    return;
  }
  const path = "/projects/" + project.id + "/tasks";
  const query = taskFilters();
  query.set("limit", "12");
  if (state.cursors.at(-1)) query.set("cursor", state.cursors.at(-1));
  state.loadingView = view;
  if (!background) {
    pollController?.abort();
    $("previous-page").disabled = true;
    $("next-page").disabled = true;
    $("export-tasks").hidden = true;
  }
  try {
    const [summary, page] = await Promise.all([
      api(path + "/summary", undefined, signal), api(path + "?" + query, undefined, signal),
    ]);
    if (view !== state.view || signal?.aborted || project !== state.project) return;
    const changed = JSON.stringify(state.tasks) !== JSON.stringify(page.items);
    state.tasks = page.items;
    state.next = page.next_cursor;
    renderMetrics(summary);
    if (changed || !background) renderRows();
    else renderPager();

    if (background) {
      if (state.selected && !state.loadingDetail) {
        await selectTask(state.selected, { background, signal });
      }
    } else {
      const selection = state.selected === selectionAtStart ? preferred : state.selected;
      const available = state.tasks.some((task) => task.id === selection);
      await selectTask((keepSelection || available) && selection ? selection : state.tasks[0]?.id ?? null);
    }
  } catch (error) {
    if (view === state.view && !background) {
      state.tasks = [];
      state.next = null;
      renderMetrics(null);
      renderRows();
      await selectTask(null);
      notice(error.message, true);
    }
  } finally {
    if (state.loadingView === view) state.loadingView = null;
  }
}

async function refreshInBackground() {
  if (document.hidden || !state.project || state.loadingView || state.loadingDetail || pollController) return;
  const controller = new AbortController();
  pollController = controller;
  try {
    await loadWorkspace(state.selected, { background: true, signal: controller.signal });
  } finally {
    pollController = null;
  }
}

function syncPolling() {
  clearInterval(pollTimer);
  if (document.hidden) {
    pollController?.abort();
    return;
  }
  pollTimer = setInterval(refreshInBackground, POLL_INTERVAL_MS);
}

async function chooseProject(project) {
  pollController?.abort();
  state.project = project;
  state.filter = "";
  state.search = "";
  $("task-query").value = "";
  $("clear-search").hidden = true;
  $("task-search").hidden = !project;
  state.cursors = [null];
  state.next = null;
  state.tasks = [];
  state.selected = null;
  $("project-title").textContent = project?.name ?? "운영 화면";
  $("project-id").textContent = project?.id ?? "";
  $("project-id").hidden = !project;
  $("add-task").disabled = !project;
  renderProjects();
  renderMetrics(null);
  renderRows();
  await selectTask(null);
  await loadWorkspace();
}

function openDialog(id) {
  const dialog = $(id);
  dialog.querySelector("form").reset();
  dialog.querySelector(".form-error").hidden = true;
  dialog.showModal();
}

function onSubmit(formId, action) {
  const form = $(formId);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    const errorBox = form.querySelector(".form-error");
    errorBox.hidden = true;
    button.disabled = true;
    try {
      await action(new FormData(form), form.closest("dialog"));
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
    }
  });
}

$("project-picker").addEventListener("change", (event) => {
  notice("");
  chooseProject(state.projects.find((item) => item.id === event.target.value));
});
$("more-projects").addEventListener("click", async (event) => {
  event.target.disabled = true;
  try {
    await loadProjects(true);
  } catch (error) {
    notice(error.message, true);
  } finally {
    event.target.disabled = false;
  }
});
$("refresh").addEventListener("click", async () => {
  notice("");
  try {
    await loadProjects();
    if (state.project) await loadWorkspace(state.selected, { keepSelection: true });
    else await chooseProject(state.projects[0]);
  } catch (error) {
    notice(error.message, true);
  }
});
for (const button of metrics) {
  button.addEventListener("click", () => {
    notice("");
    state.filter = button.dataset.status;
    state.cursors = [null];
    loadWorkspace();
  });
}
$("task-search").addEventListener("submit", (event) => {
  event.preventDefault();
  applySearch($("task-query").value);
});
$("clear-search").addEventListener("click", () => {
  applySearch("");
  $("task-query").focus();
});
function applySearch(value) {
  notice("");
  state.search = value.trim();
  $("task-query").value = state.search;
  $("clear-search").hidden = !state.search;
  state.cursors = [null];
  loadWorkspace();
}
$("previous-page").addEventListener("click", () => {
  if (state.cursors.length > 1) {
    state.cursors.pop();
    loadWorkspace();
  }
});
$("next-page").addEventListener("click", () => {
  if (state.next) {
    state.cursors.push(state.next);
    loadWorkspace();
  }
});
$("add-project").addEventListener("click", () => openDialog("project-dialog"));
function refreshTaskOptions() {
  const type = $("task-type").value;
  $("mock-task-options").hidden = type !== "mock";
  $("data-lab-task-note").hidden = type !== "data_lab";
  $("ohouse-task-note").hidden = type !== "tedoori_ohouse";
  $("tekken-task-options").hidden = type !== "tekken_replay";
  $("development-task-options").hidden = type !== "development";
  $("development-plan").required = type === "development";
}

$("task-type").addEventListener("change", refreshTaskOptions);
$("add-task").addEventListener("click", () => {
  openDialog("task-dialog");
  refreshTaskOptions();
});
for (const button of document.querySelectorAll("[data-close]")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}
onSubmit("project-form", async (form, dialog) => {
  const project = await api("/projects", { name: form.get("name") });
  dialog.close();
  state.projects.unshift(project);
  notice("프로젝트를 등록했습니다.");
  await chooseProject(project);
});
onSubmit("task-form", async (form, dialog) => {
  const body = { title: form.get("title") };
  const type = form.get("task_type");
  if (type !== "mock") {
    body.required_capability = type;
    if (type === "tekken_replay") {
      body.payload = {
        duration_seconds: Number(form.get("tekken_duration") || 180),
        upload: form.has("tekken_upload"),
        video_title: Array.from(body.title.trim()).slice(0, 100).join(""),
      };
    }
    if (type === "development") body.payload = { plan: form.get("development_plan"), checks: "tekken_offline" };
  } else {
    body.payload = { fail: form.has("fail"), delay_ms: Number(form.get("delay_ms") || 0) };
    if (form.get("message")) body.payload.message = form.get("message");
  }
  const task = await api("/projects/" + state.project.id + "/tasks", body);
  dialog.close();
  state.filter = "";
  state.search = "";
  $("task-query").value = "";
  $("clear-search").hidden = true;
  state.cursors = [null];
  notice("작업을 추가했습니다.");
  await loadWorkspace(task.id);
});

document.addEventListener("visibilitychange", () => {
  syncPolling();
  if (!document.hidden) refreshInBackground();
});
syncPolling();

(async () => {
  try {
    await loadProjects();
    const params = new URLSearchParams(location.search);
    const project = state.projects.find((item) => item.id === params.get("project")) ?? state.projects[0];
    await chooseProject(project);
    const task = params.get("task");
    if (task && state.tasks.some((item) => item.id === task)) await selectTask(task);
  } catch (error) {
    renderRows();
    notice(error.message, true);
  }
})();
