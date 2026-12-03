// 알림함: 알림 목록(읽음 처리) + 신청 중인 구독
(function () {
  const { api, fmt, esc, toast, pollNotifications, getPref, setPref, desktopOn } = window.LabGPU;
  const list = document.getElementById("noti-list");
  const subList = document.getElementById("sub-list");
  const info = document.getElementById("unread-info");
  const banner = document.getElementById("banner");

  async function load() {
    try {
      const [n, s] = await Promise.all([
        api("GET", "/api/v1/notifications"),
        api("GET", "/api/v1/subscriptions?status=PENDING"),
      ]);
      banner.hidden = true;
      info.textContent = `읽지 않은 알림 ${n.unread_count}개`;
      list.innerHTML = n.items.length
        ? n.items.map((x) => `
            <li class="item ${x.read_at ? "" : "unread"}" data-id="${x.id}">
              <div>${esc(x.message)}<div class="muted">${fmt(x.created_at)}</div></div>
              ${x.read_at ? '<span class="muted">읽음</span>' : '<button class="btn btn-secondary btn-sm" data-act="read">읽음</button>'}
            </li>`).join("")
        : `<li class="placeholder">받은 알림이 없습니다.</li>`;
      subList.innerHTML = s.items.length
        ? s.items.map((x) => `
            <li class="item" data-id="${x.id}">
              <div>GPU ${x.gpu_index} · ${esc(x.gpu_model)}<div class="muted">${fmt(x.created_at)} 신청</div></div>
              <button class="btn btn-ghost btn-sm" data-act="cancel">신청 취소</button>
            </li>`).join("")
        : `<li class="placeholder">신청 중인 알림이 없습니다. 대시보드에서 '알림 신청'을 눌러 보세요.</li>`;
    } catch (e) {
      banner.textContent = `알림을 불러오지 못했습니다: ${e.message}`;
      banner.classList.add("error");
      banner.hidden = false;
    }
  }

  list.addEventListener("click", async (ev) => {
    const btn = ev.target.closest('button[data-act="read"]');
    if (!btn) return;
    try {
      await api("PATCH", `/api/v1/notifications/${btn.closest("li").dataset.id}/read`);
      await load();
      pollNotifications();
    } catch (e) { toast("읽음 처리 실패", e.message, "error"); }
  });
  subList.addEventListener("click", async (ev) => {
    const btn = ev.target.closest('button[data-act="cancel"]');
    if (!btn) return;
    try {
      await api("DELETE", `/api/v1/subscriptions/${btn.closest("li").dataset.id}`);
      await load();
    } catch (e) { toast("취소 실패", e.message, "error"); }
  });

  // 화면 알림
  const screenToggle = document.getElementById("screen-toggle");
  screenToggle.checked = getPref("screen");
  screenToggle.addEventListener("change", () => {
    setPref("screen", screenToggle.checked);
    toast("화면 알림", screenToggle.checked ? "켰습니다." : "껐습니다. 배지 숫자는 계속 표시됩니다.");
  });

  // 데스크톱 알림
  const desktopToggle = document.getElementById("desktop-toggle");
  const desktopStatus = document.getElementById("desktop-status");
  const desktopActions = document.getElementById("desktop-actions");
  const DESKTOP_HELP = "이 사이트 탭이 열려 있으면 다른 창을 보고 있어도 Windows 알림으로 표시됩니다.";
  function renderDesktop() {
    if (!("Notification" in window)) {
      desktopToggle.checked = false;
      desktopToggle.disabled = true;
      desktopStatus.textContent = "이 브라우저는 데스크톱 알림을 지원하지 않습니다.";
    } else if (Notification.permission === "denied") {
      desktopToggle.checked = false;
      desktopToggle.disabled = true;
      desktopStatus.textContent = "브라우저에서 차단되어 있습니다. 주소창 왼쪽 아이콘 → 알림 → 허용으로 바꾼 뒤 새로고침해 주세요.";
    } else {
      desktopToggle.disabled = false;
      desktopToggle.checked = desktopOn();
      desktopStatus.textContent = DESKTOP_HELP;
    }
    desktopActions.hidden = !desktopOn();
  }
  desktopToggle.addEventListener("change", async () => {
    if (desktopToggle.checked && Notification.permission !== "granted") {
      setPref("desktop", true);
      await Notification.requestPermission();
    } else {
      setPref("desktop", desktopToggle.checked);
    }
    renderDesktop();
  });
  document.getElementById("desktop-test").addEventListener("click", () => {
    try {
      const note = new Notification("언제비어? 테스트 알림", { body: "GPU가 비면 이렇게 알려 드립니다." });
      note.onerror = () => toast("테스트 실패", "브라우저가 알림을 표시하지 못했습니다.", "error");
      toast("테스트 알림을 보냈습니다",
        "화면 오른쪽 아래에 안 보이면 Windows 설정 → 시스템 → 알림에서 사용하는 브라우저(Chrome/Edge)를 켜고, 방해 금지(집중 모드)를 꺼 주세요.");
    } catch (e) {
      toast("테스트 실패", e.message, "error");
    }
  });
  renderDesktop();

  // 메일 알림: 주소 저장 + 켜기/끄기 (주소는 유지)
  const emailForm = document.getElementById("email-form");
  const emailToggle = document.getElementById("email-toggle");
  function renderEmail(me) {
    emailForm.email.value = me.email || "";
    emailToggle.disabled = !me.email;
    emailToggle.checked = !!me.email && me.email_enabled;
  }
  emailForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const value = emailForm.email.value.trim();
    try {
      const me = await api("PATCH", "/api/v1/auth/me", value ? { email: value, email_enabled: true } : { email: null });
      renderEmail(me);
      toast("저장됨", me.email ? "이 주소로 알림 메일을 보냅니다." : "메일 주소를 지웠습니다.");
    } catch (e) {
      toast("저장 실패", e.code === "VALIDATION_ERROR" ? "이메일 형식을 확인해 주세요." : e.message, "error");
    }
  });
  emailToggle.addEventListener("change", async () => {
    try {
      const me = await api("PATCH", "/api/v1/auth/me", { email_enabled: emailToggle.checked });
      renderEmail(me);
      toast("메일 알림", me.email_enabled ? "켰습니다." : "껐습니다. 주소는 그대로 남아 있습니다.");
    } catch (e) {
      emailToggle.checked = !emailToggle.checked;
      toast("변경 실패", e.message, "error");
    }
  });

  document.addEventListener("labgpu:notifications", load);
  load();
})();
