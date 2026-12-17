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
    // 진행 중인 내 예약은 카드 아래 "반납하기" 버튼으로 처리하므로 여기서는 다음 예약 취소만 둔다.
    const cancel = r.is_mine && !isCurrent
      ? ` <button class="link-btn" data-act="cancel-res" data-rid="${r.id}" data-active="${isCurrent ? 1 : 0}">${isCurrent ? "반납" : "취소"}</button>`
      : "";
    return `${fmt(r.start_at)} ~ ${fmt(r.end_at)} (${who})${cancel}`;
  }

  function card(g, serverNow) {
    const pct = g.memory_total_mib ? Math.min(100, (g.memory_used_mib / g.memory_total_mib) * 100) : 0;
    const util = Math.max(0, Math.min(100, Number(g.utilization_pct) || 0));
    const ageSec = g.last_collected_at ? (serverNow - new Date(g.last_collected_at)) / 1000 : Infinity;
    const delayed = ageSec > DELAY_WARN_SECONDS;
    const users = g.users.length ? g.users.map((u) => (u === "unregistered" ? "확인 불가" : u)).map(esc).join(", ") : "-";

    // 유휴 점유는 연산이 멈췄지만 기존 프로세스가 남은 상태다.
    const holdMin = g.idle_hold && g.compute_idle_since
      ? Math.floor((serverNow - new Date(g.compute_idle_since)) / 60000) : null;
    const hold = holdMin !== null
      ? `<div class="hold">유휴 점유 · ${holdMin}분째 연산 없음 · 기존 프로세스가 다시 연산할 수 있습니다</div>`
      : "";
    const overdue = g.end_status === "OVERDUE"
      ? `<div class="hold warn">예약 종료 후에도 GPU를 사용 중입니다. 다음 예약자는 실제 반납을 확인해 주세요.</div>` : "";
    const nextRisk = g.state === "IN_USE" && g.next_reservation && g.next_reservation.is_mine
      ? `<div class="hold warn">내 다음 예약이 있습니다. 현재 GPU가 사용 중이므로 시작 전에 상태를 확인해 주세요.</div>` : "";

    const canNow = g.state === "AVAILABLE" && !delayed;
    const canFuture = g.state !== "UNKNOWN";
    const mine = g.current_reservation && g.current_reservation.is_mine ? g.current_reservation : null;
    let actions;
    if (mine) {
      // 지금 내가 쓰는 시간이면 반납을 주 버튼으로 둔다. 내 GPU에 알림 신청은 의미가 없어 뺀다.
      actions = `<button class="btn btn-primary" data-act="cancel-res" data-rid="${mine.id}" data-active="1">반납하기</button>
                 <button class="btn btn-ghost" data-act="reserve" ${canFuture ? "" : "disabled"}>예약하기</button>`;
    } else if (g.state === "AVAILABLE") {
      actions = `<button class="btn btn-primary" data-act="reserve" data-now="1" ${canNow ? "" : "disabled"}>사용 시간 등록</button>`;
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
        ${overdue}${nextRisk}
        <div class="meters">
          <span>사용률</span>
          <div class="bar" aria-label="GPU 사용률 ${util}%"><i style="width:${util}%"></i></div>
          <b>${g.utilization_pct}%</b>
          <span>VRAM</span>
          <div class="bar vram" aria-label="VRAM 사용 ${pct.toFixed(0)}%"><i style="width:${pct}%"></i></div>
          <b>${gb(g.memory_used_mib)} / ${gb(g.memory_total_mib)} GB</b>
        </div>
        <dl class="kv">
          <dt>프로세스 소유자</dt><dd>${users}</dd>
          <dt>종료 예정</dt><dd>${endText(g)}</dd>
          <dt>${g.current_reservation ? "진행 중 예약" : "다음 예약"}</dt><dd>${reservationText(g)}</dd>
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
  const statusBox = document.getElementById("reserve-status");
  const submitBtn = document.getElementById("reserve-submit");
  const slotList = document.getElementById("reserve-slots");
  const track = document.getElementById("tl-track");
  const ticks = document.getElementById("tl-ticks");
  const chips = document.getElementById("dur-chips");
  const HOUR = 3600 * 1000;
  const MAX_HOURS = 24;
  const TL_SPAN = 24 * HOUR;
  const hhmm = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", hour12: false });
  const kstDay = (ms) => toKstInput(new Date(ms)).slice(0, 10);
  let target = null;
  let slots = [];
  let tlStart = Date.now();

  const ms = (v) => (v ? new Date(fromKstInput(v)).getTime() : NaN);
  const sel = () => ({ s: ms(form.start.value), e: ms(form.end.value) });
  const who = (r) => (r.is_mine ? "내 예약" : esc(r.user_display_name));
  function range(s, e) {
    const tail = kstDay(s) === kstDay(e) ? hhmm.format(e) : fmt(new Date(e).toISOString());
    return `${fmt(new Date(s).toISOString())} ~ ${tail}`;
  }
  function durText(d) {
    const h = Math.floor(d / HOUR), m = Math.round((d % HOUR) / 60000);
    return [h ? `${h}시간` : "", m ? `${m}분` : ""].filter(Boolean).join(" ") || "0분";
  }
  const conflictsOf = (s, e) => slots.filter((r) => new Date(r.start_at) < e && new Date(r.end_at) > s);

  // 겹치지 않는 가장 이른 시작 시각 (s 이후, 길이 d 유지)
  function nextFree(s, d) {
    for (let i = 0; i < 100; i++) {
      const c = conflictsOf(s, s + d);
      if (!c.length) return s;
      s = Math.ceil(Math.max(...c.map((r) => new Date(r.end_at).getTime())) / 60000) * 60000; // 입력칸이 분 단위라 올림
    }
    return s;
  }
  function setRange(s, e) {
    form.start.value = toKstInput(new Date(s));
    form.end.value = toKstInput(new Date(e));
    update();
  }

  const pos = (t) => Math.max(0, Math.min(100, ((t - tlStart) / TL_SPAN) * 100));
  function renderTimeline() {
    const { s, e } = sel();
    let html = "";
    for (let t = Math.ceil(tlStart / HOUR) * HOUR; t < tlStart + TL_SPAN; t += HOUR) html += `<b style="left:${pos(t)}%"></b>`;
    html += slots.map((r) => {
      const a = pos(new Date(r.start_at).getTime()), b = pos(new Date(r.end_at).getTime());
      if (b <= 0 || a >= 100) return "";
      return `<i class="tl-block${r.is_mine ? " mine" : ""}" style="left:${a}%;width:${Math.max(b - a, .6)}%"
                title="${range(new Date(r.start_at).getTime(), new Date(r.end_at).getTime())} · ${who(r)}"></i>`;
    }).join("");
    if (s < e && e > tlStart && s < tlStart + TL_SPAN) {
      const a = pos(s), b = pos(e);
      html += `<i class="tl-sel${conflictsOf(s, e).length ? " bad" : ""}" style="left:${a}%;width:${Math.max(b - a, .6)}%"></i>`;
    }
    track.innerHTML = html;

    let t = Math.ceil(tlStart / HOUR) * HOUR, tk = `<span style="left:0">지금</span>`;
    for (; t < tlStart + TL_SPAN; t += HOUR) {
      const h = Number(hhmm.format(t).slice(0, 2)) % 24;
      if (h % 6 === 0 && pos(t) > 8 && pos(t) < 95) tk += `<span style="left:${pos(t)}%">${h === 0 ? "자정" : h + "시"}</span>`;
    }
    ticks.innerHTML = tk;
  }

  function renderSlots() {
    slotList.hidden = !slots.length; // 예약이 없으면 빈 타임라인만으로 충분하다
    if (!slots.length) return;
    const { s, e } = sel();
    slotList.innerHTML = slots.map((r) => {
      const a = new Date(r.start_at).getTime(), b = new Date(r.end_at).getTime();
      const hit = a < e && b > s;
      return `<li class="${hit ? "hit" : ""}${r.is_mine ? " mine" : ""}"><span>${range(a, b)}</span><span>${who(r)}</span></li>`;
    }).join("");
  }

  // 입력이 바뀔 때마다: 타임라인·목록 갱신 + 겹침/유효성 안내 + 예약 버튼 활성화
  function update() {
    const { s, e } = sel();
    const d = e - s;
    for (const b of chips.querySelectorAll("button")) b.classList.toggle("on", d === Number(b.dataset.h) * HOUR);
    renderTimeline();
    renderSlots();

    let msg = "", cls = "", ok = false;
    const c = isNaN(d) ? [] : conflictsOf(s, e);
    if (isNaN(d)) msg = "시작과 종료 시간을 입력하세요.";
    else if (d <= 0) { msg = "종료가 시작보다 늦어야 합니다."; cls = "bad"; }
    else if (d > MAX_HOURS * HOUR) { msg = `한 번에 최대 ${MAX_HOURS}시간까지 예약할 수 있습니다.`; cls = "bad"; }
    else if (s < Date.now() - 60 * 1000) { msg = "시작 시간이 이미 지났습니다."; cls = "bad"; }
    else if (c.length) {
      const free = nextFree(s, d);
      msg = `이미 예약된 시간입니다: ${c.map((r) => `${range(new Date(r.start_at).getTime(), new Date(r.end_at).getTime())} ${who(r)}`).join(", ")}
             <br><button type="button" class="link-btn" id="jump-free">${range(free, free + d)}로 옮기기</button>`;
      cls = "bad";
    } else { msg = `${range(s, e)} · ${durText(d)}`; cls = "good"; ok = true; }
    statusBox.innerHTML = msg;
    statusBox.className = `res-status ${cls}`;
    statusBox.hidden = ok; // 정상이면 입력칸과 사용 시간 버튼이 이미 보여 주므로 문제가 있을 때만 띄운다
    submitBtn.disabled = !ok;
  }

  async function loadSlots(gpuId, keepUserRange) {
    slotList.hidden = false;
    slotList.innerHTML = `<li class="muted">불러오는 중…</li>`;
    const to = new Date(Date.now() + 48 * HOUR).toISOString();
    try {
      const data = await api("GET", `/api/v1/reservations?gpu_id=${gpuId}&to=${encodeURIComponent(to)}`);
      if (!target || target.id !== gpuId) return;
      slots = data.items.filter((r) => new Date(r.end_at) > Date.now());
      if (!keepUserRange) {
        // 기본값이 기존 예약과 겹치면 가장 가까운 빈 시간으로 옮겨 둔다
        const { s, e } = sel();
        const free = nextFree(s, e - s);
        if (free !== s) { setRange(free, free + (e - s)); return; }
      }
      update();
    } catch (e) {
      slotList.innerHTML = `<li class="warn">예약 목록을 불러오지 못했습니다. (${esc(e.message)})</li>`;
    }
  }

  let lastDur = 2 * HOUR;
  form.start.addEventListener("input", () => {
    // 시작을 바꾸면 사용 시간은 그대로 두고 종료를 함께 옮긴다
    const s = ms(form.start.value);
    if (!isNaN(s)) form.end.value = toKstInput(new Date(s + lastDur));
    update();
  });
  form.end.addEventListener("input", () => {
    const { s, e } = sel();
    if (e > s) lastDur = e - s;
    update();
  });
  chips.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-h]");
    if (!b) return;
    const s = ms(form.start.value);
    if (isNaN(s)) return;
    lastDur = Number(b.dataset.h) * HOUR;
    setRange(s, s + lastDur);
  });
  statusBox.addEventListener("click", (ev) => {
    if (ev.target.id !== "jump-free") return;
    const { s, e } = sel();
    const free = nextFree(s, e - s);
    setRange(free, free + (e - s));
  });
  track.addEventListener("click", (ev) => {
    // 이미 예약된 구간을 눌러도 그 시각으로 옮긴다. 겹치면 빨간 표시와 안내가 떠서 차단을 바로 보여 준다.
    const rect = track.getBoundingClientRect();
    const t = tlStart + ((ev.clientX - rect.left) / rect.width) * TL_SPAN;
    let s = Math.round(t / (10 * 60 * 1000)) * 10 * 60 * 1000; // 10분 단위
    s = Math.max(s, Date.now() + 60 * 1000);
    s = Math.ceil(s / 60000) * 60000;
    setRange(s, s + lastDur);
  });

  function openReserve(g, immediate) {
    const sameGpu = target && target.id === g.id;
    target = g;
    tlStart = Date.now();
    document.getElementById("reserve-title").textContent = immediate
      ? `GPU ${g.gpu_index} 사용 시간 등록` : `GPU ${g.gpu_index} 예약`;
    submitBtn.textContent = immediate ? "사용 시간 등록" : "예약하기";
    document.getElementById("reserve-hint").textContent = immediate
      ? "지금부터 사용할 시간을 고르세요. (최대 24시간)"
      : "사용 전에 GPU가 비었는지 확인해 주세요. (최대 24시간)";
    const keep = sameGpu && !!form.start.value;
    if (!keep) {
      const start = new Date(Date.now() + (immediate ? 0 : 10 * 60 * 1000));
      start.setSeconds(0, 0);
      if (immediate) start.setMinutes(start.getMinutes() + 1);
      lastDur = 2 * HOUR;
      form.start.value = toKstInput(start);
      form.end.value = toKstInput(new Date(start.getTime() + lastDur));
    }
    errBox.hidden = true;
    slots = [];
    update();
    loadSlots(g.id, keep);
    dialog.showModal();
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!target) return;
    errBox.hidden = true;
    submitBtn.disabled = true;
    const immediate = target.state === "AVAILABLE";
    try {
      await api("POST", "/api/v1/reservations", {
        gpu_id: target.id,
        start_at: fromKstInput(form.start.value),
        end_at: fromKstInput(form.end.value),
      });
      dialog.close();
      form.reset();
      target = null;
      toast(immediate ? "사용 시간 등록 완료" : "예약 완료", "예약 목록에서 확인할 수 있습니다.");
      refresh();
    } catch (e) {
      // 그사이 다른 사람이 예약한 경우: 목록을 다시 불러오면 겹침 안내가 갱신된다
      if (e.code === "RESERVATION_CONFLICT") { loadSlots(target.id, true); return; }
      errBox.textContent = e.message;
      errBox.hidden = false;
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
