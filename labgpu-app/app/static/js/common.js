// 공통: API 호출(CSRF), 시간 표시(KST), 토스트, 읽지 않은 알림 polling
(function () {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const pollSeconds = Number(document.querySelector('meta[name="poll-seconds"]')?.content || 15);

  class ApiError extends Error {
    constructor(status, code, message, conflict) {
      super(message);
      this.status = status;
      this.code = code;
      this.conflict = conflict || null;
    }
  }

  async function api(method, url, body) {
    const opts = { method, headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (method !== "GET") opts.headers["X-CSRF-Token"] = csrf;
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(url, opts);
    } catch (e) {
      throw new ApiError(0, "NETWORK", "서버에 연결할 수 없습니다.");
    }
    if (res.status === 401) {
      location.href = "/login";
      throw new ApiError(401, "UNAUTHORIZED", "로그인이 필요합니다.");
    }
    if (res.status === 204) return null;
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      const err = data?.error || {};
      throw new ApiError(res.status, err.code || "HTTP_" + res.status, err.message || "요청에 실패했습니다.", err.conflict);
    }
    return data;
  }

  const kstFmt = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  });
  const kstTime = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  });
  const fmt = (iso) => (iso ? kstFmt.format(new Date(iso)) : "-");
  const fmtTime = (iso) => (iso ? kstTime.format(new Date(iso)) : "-");

  // <input type=datetime-local> 값은 KST로 해석한다.
  function toKstInput(date) {
    const p = Object.fromEntries(
      new Intl.DateTimeFormat("en-CA", {
        timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", hour12: false,
      }).formatToParts(date).map((x) => [x.type, x.value])
    );
    const hour = p.hour === "24" ? "00" : p.hour;
    return `${p.year}-${p.month}-${p.day}T${hour}:${p.minute}`;
  }
  const fromKstInput = (value) => (value ? `${value}:00+09:00` : null);

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function toast(title, message, kind) {
    const box = document.getElementById("toasts");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "toast" + (kind === "error" ? " error" : "");
    el.innerHTML = `<strong>${esc(title)}</strong>${esc(message || "")}`;
    box.appendChild(el);
    setTimeout(() => el.remove(), 6000);
  }

  // ----- 읽지 않은 알림: 배지 + 새 알림 토스트 -----
  const TOASTED_KEY = "labgpu.toasted";
  const toasted = new Set(JSON.parse(sessionStorage.getItem(TOASTED_KEY) || "[]"));

  // 알림 방식 설정 (이 브라우저에 저장). 기본: 화면 켜짐, 데스크톱은 권한 허용 시 켜짐
  const PREF_KEY = { screen: "labgpu.pref.screen", desktop: "labgpu.pref.desktop" };
  const getPref = (k) => localStorage.getItem(PREF_KEY[k]) !== "off";
  const setPref = (k, on) => localStorage.setItem(PREF_KEY[k], on ? "on" : "off");
  const desktopOn = () => "Notification" in window && Notification.permission === "granted" && getPref("desktop");

  // 데스크톱(OS) 알림: 켜져 있고 최근 알림일 때만. tag로 여러 탭에서 중복 표시 방지
  const DESKTOP_MAX_AGE_MS = 10 * 60 * 1000;
  function desktopNotify(n) {
    if (!desktopOn()) return;
    if (Date.now() - new Date(n.created_at).getTime() > DESKTOP_MAX_AGE_MS) return;
    try {
      const note = new Notification("언제비어? 가용 알림", { body: n.message, tag: n.id });
      note.onclick = () => { window.focus(); location.href = "/"; note.close(); };
    } catch (e) { /* 일부 브라우저는 페이지에서 직접 생성 불가 */ }
  }

  // 알림 신청 버튼 등 사용자 동작에서 호출: 아직 묻지 않았으면 권한 요청
  function askDesktopPermission() {
    if ("Notification" in window && Notification.permission === "default" && getPref("desktop")) {
      Notification.requestPermission().catch(() => {});
    }
  }

  async function pollNotifications() {
    try {
      const data = await api("GET", "/api/v1/notifications?unread_only=true");
      const badge = document.getElementById("unread-badge");
      if (badge) {
        badge.textContent = data.unread_count;
        badge.hidden = data.unread_count === 0;
      }
      for (const n of data.items.slice().reverse()) {
        if (!toasted.has(n.id)) {
          toasted.add(n.id);
          if (getPref("screen")) toast("가용 알림", n.message);
          desktopNotify(n);
        }
      }
      sessionStorage.setItem(TOASTED_KEY, JSON.stringify([...toasted].slice(-200)));
      document.dispatchEvent(new CustomEvent("labgpu:notifications", { detail: data }));
    } catch (e) {
      /* 배지는 다음 주기에 다시 시도 */
    }
  }

  document.getElementById("logout-btn")?.addEventListener("click", async () => {
    try { await api("POST", "/api/v1/auth/logout"); } finally { location.href = "/login"; }
  });

  if (document.getElementById("unread-badge")) {
    pollNotifications();
    // 데스크톱 알림을 위해 탭이 백그라운드여도 확인 (브라우저가 주기를 늦출 수 있음)
    setInterval(pollNotifications, pollSeconds * 1000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) pollNotifications(); });
  }

  window.LabGPU = { api, ApiError, fmt, fmtTime, toKstInput, fromKstInput, esc, toast, pollSeconds, pollNotifications, askDesktopPermission, getPref, setPref, desktopOn };
})();
