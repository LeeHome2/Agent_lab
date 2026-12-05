(() => {
  const summary = document.getElementById("worker-summary");
  const workers = document.getElementById("worker-rows");
  const usage = document.getElementById("worker-usage-rows");
  const states = {
    running: "실행 중", lease_expired: "Lease 만료", idle: "대기 중",
    offline: "오프라인", disabled: "비활성", completed: "완료", failed: "실패", cancelled: "취소",
  };
  const operations = {
    "Mock execution": "Mock 실행", "Data Lab experiment": "Data Lab 실험",
    "Summer-house brief validation": "여름집 사양 검증", "Provider canary": "구독 검증",
    "Tekken 8 replay recording": "철권 8 리플레이 녹화",
    "Implement and test development plan": "개발 계획 구현·테스트",
  };
  const numbers = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 1 });
  let timer;
  let pending;

  function table(body, rows, count, empty) {
    const fragment = document.createDocumentFragment();
    for (const values of rows.length ? rows : [[empty]]) {
      const row = document.createElement("tr");
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = value;
        if (!rows.length) cell.colSpan = count;
        row.append(cell);
      }
      fragment.append(row);
    }
    body.replaceChildren(fragment);
  }

  function measured(value, suffix) {
    return typeof value === "number" ? numbers.format(value) + suffix : "미수집";
  }

  async function refresh() {
    clearTimeout(timer);
    pending?.abort();
    if (document.hidden) return;
    const controller = new AbortController();
    const deadline = setTimeout(() => controller.abort(), 4500);
    pending = controller;
    try {
      const response = await fetch("/operations/workers", { cache: "no-store", signal: controller.signal });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (pending !== controller) return;
      const active = data.workers.filter((item) => item.state === "running").length;
      summary.textContent = `실행 ${active} · 대기 작업 ${data.queued_tasks} · ${new Date(data.observed_at).toLocaleTimeString("ko-KR")}`;
      table(workers, data.workers.map((item) => [
        item.worker, states[item.state] ?? item.state,
        [operations[item.operation], item.project, item.task].filter(Boolean).join(" · "),
        measured(item.cpu_percent, "%"),
        measured(typeof item.rss_bytes === "number" ? item.rss_bytes / 1048576 : null, " MiB"),
        item.token_state === "awaiting_receipt" ? "응답 대기" : item.token_state === "not_applicable" ? "미사용" : "미보고",
      ]), 6, "관측된 Worker가 없습니다.");
      table(usage, data.recent_provider_runs.map((item) => [
        [item.provider, item.task, states[item.status]].filter(Boolean).join(" · "),
        ...["input_tokens", "output_tokens", "cached_input_tokens", "cache_creation_input_tokens"]
          .map((key) => item.token_usage?.[key]?.toLocaleString("ko-KR") ?? "미보고"),
      ]), 5, "기록된 모델 실행이 없습니다.");
    } catch {
      if (pending !== controller || document.hidden) return;
      summary.textContent = "연결 끊김";
      table(workers, [], 6, "Worker 상태를 확인할 수 없습니다.");
      table(usage, [], 5, "모델 실행 기록을 확인할 수 없습니다.");
    } finally {
      clearTimeout(deadline);
      if (pending === controller && !document.hidden) timer = setTimeout(refresh, 5000);
    }
  }

  document.addEventListener("visibilitychange", refresh);
  document.getElementById("refresh").addEventListener("click", refresh);
  refresh();
})();
