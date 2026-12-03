// 대시보드: GET /api/v1/gpus 를 15초마다 polling. 실패 시 마지막 데이터를 유지하고 경고 표시.
(function () {
  const { api, fmt, fmtTime, toKstInput, fromKstInput, esc, toast, pollSeconds, askDesktopPermission } = window.LabGPU;
  const STATE_LABEL = {
    IN_USE: "사용 중", AVAILABLE: "사용 가능", RESERVED: "예약됨", CHECKING: "확인 중", UNKNOWN: "상태 불명",
  };
  const DELAY_WARN_SECONDS = 90; // 마지막 수집이 이보다 오래되면 '수집 지연' 표시

  const grid = document.getElementById("gpu-grid");
  const banner = document.getElementById("banner");
  const refreshInfo = document.getElementById("refresh-info");
  const sourceBadge = document.getElementById("source-badge");

  let gpus = [];
  let lastOkAt = null;
  let loading = false;

  function showBanner(text, isError) {
    banner.textContent = text;
    banner.classList.toggle("error", !!isError);
    banner.hidden = !text;
  }

  const gb = (mib) => (mib / 1024).toFixed(1);

  function endText(g) {
    if (g.state !== "IN_USE") return "-";
    if (g.end_status === "SCHEDULED") return `${fmt(g.expected_end_at)}`;
    if (g.end_status === "OVERDUE") return `<span class="warn">초과 (${fmt(g.expected_end_at)} 종료 예정이었음)</span>`;
    return `<span class="muted">미등록</span>`;
  }

  function reservationText(g) {
    const r = g.current_reservation || g.next_reservation;
    if (!r) return "-";
    const who = r.is_mine ? "나" : esc(r.user_display_name);
    const isCurrent = r === g.current_reservation;
    const cancel = r.is_mine
      ? ` <button class="link-btn" data-act="cancel-res" data-rid="${r.id}" data-active="${isCurrent ? 1 : 0}">${isCurrent ? "반납" : "취소"}</button>`
      : "";
    return `${fmt(r.start_at)} ~ ${fmt(r.end_at)} (${who})${cancel}`;
  }

  function card(g, serverNow) {
    const pct = g.memory_total_mib ? Math.min(100, (g.memory_used_mib / g.memory_total_mib) * 100) : 0;
    const ageSec = g.last_collected_at ? (serverNow - new Date(g.last_collected_at)) / 1000 : Infinity;
    const delayed = ageSec > DELAY_WARN_SECONDS;
    const users = g.users.length ? g.users.map((u) => (u === "unregistered" ? "미등록 사용자" : u)).map(esc).join(", ") : "-";

    // 유휴 점유: 프로세스가 VRAM을 잡고 있지만 사용률이 10분 이상 낮아 '사용 가능'으로 본 경우
    const holdMin = g.idle_hold && g.compute_idle_since
      ? Math.floor((serverNow - new Date(g.compute_idle_since)) / 60000) : null;
    const hold = holdMin !== null
      ? `<div class="hold">유휴 점유 · ${holdMin}분째 연산 없음 · 남은 VRAM ${gb(g.memory_total_mib - g.memory_used_mib)} GB</div>`
      : "";

    const canNow = g.state === "AVAILABLE" && !delayed;
    const canFuture = g.state !== "UNKNOWN";
    let actions;
    if (g.state === "AVAILABLE") {
      actions = `<button class="btn btn-primary" data-act="reserve" data-now="1" ${canNow ? "" : "disabled"}>GPU 예약</button>`;
    } else {
      const subBtn = g.my_subscription_id
        ? `<button class="btn btn-ghost" data-act="unsubscribe" title="비면 알려주는 알림을 취소합니다">알림 취소</button>`
        : `<button class="btn btn-secondary" data-act="subscribe" title="이 GPU가 비면 알려 드립니다">알림 신청</button>`;
      actions = `<button class="btn btn-ghost" data-act="reserve" ${canFuture ? "" : "disabled"}
                   title="${canFuture ? "" : "상태를 확인할 수 없어 예약할 수 없습니다"}">예약하기</button>${subBtn}`;
    }

    return `
      <article class="card st-${g.state}" data-id="${g.id}">
        <div class="card-head">
          <h3>GPU ${g.gpu_index} · ${esc(g.model)}</h3>
          <span class="state ${g.state}">${STATE_LABEL[g.state] || g.state}</span>
        </div>
        ${hold}
        <div class="bar" aria-label="VRAM 사용률 ${pct.toFixed(0)}%"><i style="width:${pct}%"></i></div>
        <dl class="kv">
          <dt>VRAM</dt><dd>${gb(g.memory_used_mib)} / ${gb(g.memory_total_mib)} GB · 사용률 ${g.utilization_pct}%</dd>
          <dt>사용자</dt><dd>${users}</dd>
          <dt>종료 예정</dt><dd>${endText(g)}</dd>
          <dt>예약</dt><dd>${reservationText(g)}</dd>
          <dt>최신 수집</dt><dd>${fmtTime(g.last_collected_at)}
            ${delayed ? '<span class="warn"> · 수집 지연</span>' : ""}</dd>
          <dt>서버</dt><dd>${esc(g.server_name)} ${g.source === "mock" ? '<span class="chip chip-mock">MOCK</span>' : '<span class="chip">REAL</span>'}</dd>
        </dl>
        <div class="card-actions">${actions}</div>
      </article>`;
  }

  function render(data) {
    const c = data.counts;
    for (const k of ["total", "in_use", "available", "reserved", "checking", "unknown"]) {
      document.getElementById("c-" + k).textContent = c[k];
    }
    sourceBadge.hidden = !data.items.some((g) => g.source === "mock");
    if (!data.items.length) {
      grid.innerHTML = `<div class="placeholder">등록된 GPU가 없습니다. Agent가 데이터를 보내면 여기에 표시됩니다.</div>`;
      return;
    }
    const serverNow = new Date(data.server_time);
    grid.innerHTML = data.items.map((g) => card(g, serverNow)).join("");
  }

  async function refresh() {
    if (loading) return;
    loading = true;
    try {
      const data = await api("GET", "/api/v1/gpus");
      gpus = data.items;
      lastOkAt = new Date();
      render(data);
      showBanner("");
      refreshInfo.textContent = `${pollSeconds}초마다 자동 갱신 · 마지막 갱신 ${fmtTime(lastOkAt.toISOString())}`;
    } catch (e) {
      if (lastOkAt) {
        showBanner(`갱신 실패: ${e.message} — ${fmtTime(lastOkAt.toISOString())} 데이터를 표시 중입니다.`, true);
      } else {
        grid.innerHTML = `<div class="placeholder">GPU 정보를 불러오지 못했습니다. (${esc(e.message)})</div>`;
        showBanner("API 오류: 잠시 후 자동으로 다시 시도합니다.", true);
      }
    } finally {
      loading = false;
    }
  }

  // ----- 예약 모달 -----
  const dialog = document.getElementById("reserve-dialog");
  const form = document.getElementById("reserve-form");
  const errBox = document.getElementById("reserve-error");
  const submitBtn = document.getElementById("reserve-submit");
  const slotList = document.getElementById("reserve-slots");
  let target = null;
  let slots = [];

  function overlaps(r) {
    const s = fromKstInput(form.start.value), e = fromKstInput(form.end.value);
    if (!s || !e) return false;
    return new Date(r.start_at) < new Date(e) && new Date(r.end_at) > new Date(s);
  }

  function renderSlots() {
    if (!slots.length) {
      slotList.innerHTML = `<li class="muted">예약 없음 — 원하는 시간을 자유롭게 고르세요.</li>`;
      return;
    }
    slotList.innerHTML = slots.map((r) => `
      <li class="${overlaps(r) ? "overlap" : ""}">${fmt(r.start_at)} ~ ${fmt(r.end_at)} · ${r.is_mine ? "나" : esc(r.user_display_name)}
        ${overlaps(r) ? " (입력한 시간과 겹침)" : ""}</li>`).join("");
  }

  async function loadSlots(gpuId) {
    slotList.innerHTML = `<li class="muted">불러오는 중…</li>`;
    const to = new Date(Date.now() + 48 * 3600 * 1000).toISOString();
    try {
      const data = await api("GET", `/api/v1/reservations?gpu_id=${gpuId}&to=${encodeURIComponent(to)}`);
      if (target && target.id === gpuId) { slots = data.items; renderSlots(); }
    } catch (e) {
      slotList.innerHTML = `<li class="warn">예약 목록을 불러오지 못했습니다. (${esc(e.message)})</li>`;
    }
  }
  form.start.addEventListener("input", renderSlots);
  form.end.addEventListener("input", renderSlots);

  function openReserve(g, immediate) {
    const sameGpu = target && target.id === g.id;
    target = g;
    document.getElementById("reserve-title").textContent = `GPU ${g.gpu_index} 예약`;
    document.getElementById("reserve-hint").textContent = immediate
      ? "지금 바로 사용할 시간을 입력하세요. (최대 24시간)"
      : "현재 사용 중이거나 확인 중인 GPU는 이후 시간으로 예약할 수 있습니다. (최대 24시간)";
    if (!sameGpu || !form.start.value) {
      const start = new Date(Date.now() + (immediate ? 0 : 10 * 60 * 1000));
      start.setSeconds(0, 0);
      if (immediate) start.setMinutes(start.getMinutes() + 1);
      form.start.value = toKstInput(start);
      form.end.value = toKstInput(new Date(start.getTime() + 2 * 3600 * 1000));
    }
    errBox.hidden = true;
    slots = [];
    loadSlots(g.id);
    dialog.showModal();
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!target) return;
    errBox.hidden = true;
    submitBtn.disabled = true;
    try {
      await api("POST", "/api/v1/reservations", {
        gpu_id: target.id,
        start_at: fromKstInput(form.start.value),
        end_at: fromKstInput(form.end.value),
      });
      dialog.close();
      form.reset();
      target = null;
      toast("예약 완료", "예약 목록에서 확인할 수 있습니다.");
      refresh();
    } catch (e) {
      // 409 등 실패 시 입력값은 그대로 두고 메시지만 표시
      const c = e.conflict;
      errBox.textContent = c
        ? `${e.message} (${fmt(c.start_at)} ~ ${fmt(c.end_at)}, ${c.is_mine ? "내 예약" : c.user_display_name})`
        : e.message;
      errBox.hidden = false;
      if (e.code === "RESERVATION_CONFLICT") loadSlots(target.id);
    } finally {
      submitBtn.disabled = false;
    }
  });
  document.getElementById("reserve-cancel").addEventListener("click", () => dialog.close());

  grid.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("button[data-act]");
    if (!btn) return;
    const g = gpus.find((x) => x.id === btn.closest(".card").dataset.id);
    if (!g) return;
    if (btn.dataset.act === "cancel-res") {
      const active = btn.dataset.active === "1";
      if (!confirm(active ? "지금 사용을 끝내고 GPU를 반납할까요?" : "이 예약을 취소할까요?")) return;
      btn.disabled = true;
      try {
        await api("DELETE", `/api/v1/reservations/${btn.dataset.rid}`);
        toast(active ? "반납 완료" : "예약 취소", `GPU ${g.gpu_index} ${active ? "반납" : "예약 취소"} 완료`);
      } catch (e) {
        toast("처리 실패", e.message, "error");
      }
      refresh();
      return;
    }
    if (btn.dataset.act === "reserve") openReserve(g, btn.dataset.now === "1");
    if (btn.dataset.act === "subscribe") {
      askDesktopPermission();
      btn.disabled = true;
      try {
        const r = await api("POST", "/api/v1/subscriptions", { gpu_id: g.id });
        toast(r.status === "already_available" ? "지금 사용 가능" : "알림 신청", r.message);
        refresh();
      } catch (e) {
        toast("알림 신청 실패", e.message, "error");
        btn.disabled = false;
      }
    }
    if (btn.dataset.act === "unsubscribe") {
      btn.disabled = true;
      try {
        await api("DELETE", `/api/v1/subscriptions/${g.my_subscription_id}`);
        toast("알림 취소", `GPU ${g.gpu_index} 알림을 취소했습니다.`);
        refresh();
      } catch (e) {
        toast("알림 취소 실패", e.message, "error");
        refresh();
      }
    }
  });

  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, pollSeconds * 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();
