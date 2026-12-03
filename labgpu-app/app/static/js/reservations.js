// 예약 목록: 끝나지 않은 예약을 시작 시각 순으로 표시
(function () {
  const { api, fmt, esc, toast, pollSeconds } = window.LabGPU;
  const body = document.getElementById("res-body");
  const banner = document.getElementById("banner");
  const mineOnly = document.getElementById("mine-only");

  async function load() {
    try {
      const data = await api("GET", "/api/v1/reservations" + (mineOnly.checked ? "?mine=true" : ""));
      banner.hidden = true;
      const now = new Date();
      if (!data.items.length) {
        body.innerHTML = `<tr><td colspan="6" class="placeholder">예정된 예약이 없습니다.</td></tr>`;
        return;
      }
      body.innerHTML = data.items.map((r) => {
        const active = new Date(r.start_at) <= now && now < new Date(r.end_at);
        return `<tr>
          <td>GPU ${r.gpu_index} · ${esc(r.gpu_model)} <span class="muted">(${esc(r.server_name)})</span></td>
          <td class="${r.is_mine ? "mine" : ""}">${r.is_mine ? "나" : esc(r.user_display_name)}</td>
          <td>${fmt(r.start_at)}</td>
          <td>${fmt(r.end_at)}</td>
          <td>${active ? "사용 시간" : "예정"}</td>
          <td>${r.is_mine
            ? `<button class="btn btn-ghost btn-sm" data-act="cancel" data-id="${r.id}" data-active="${active ? 1 : 0}">${active ? "반납" : "취소"}</button>`
            : ""}</td>
        </tr>`;
      }).join("");
    } catch (e) {
      banner.textContent = `예약 목록을 불러오지 못했습니다: ${e.message}`;
      banner.classList.add("error");
      banner.hidden = false;
    }
  }

  body.addEventListener("click", async (ev) => {
    const btn = ev.target.closest('button[data-act="cancel"]');
    if (!btn) return;
    const active = btn.dataset.active === "1";
    if (!confirm(active ? "지금 사용을 끝내고 GPU를 반납할까요?" : "이 예약을 취소할까요?")) return;
    btn.disabled = true;
    try {
      await api("DELETE", `/api/v1/reservations/${btn.dataset.id}`);
      toast(active ? "반납 완료" : "예약 취소", active ? "GPU를 반납했습니다." : "예약을 취소했습니다.");
    } catch (e) {
      toast("처리 실패", e.message, "error");
    }
    load();
  });

  mineOnly.addEventListener("change", load);
  load();
  setInterval(() => { if (!document.hidden) load(); }, pollSeconds * 1000);
})();
