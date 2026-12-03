(function () {
  const form = document.getElementById("login-form");
  const err = document.getElementById("login-error");
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    err.hidden = true;
    const btn = form.querySelector("button");
    btn.disabled = true;
    try {
      const res = await fetch("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ username: form.username.value.trim(), password: form.password.value }),
      });
      if (res.ok) {
        location.href = "/";
        return;
      }
      const data = await res.json().catch(() => null);
      err.textContent = data?.error?.message || "로그인에 실패했습니다.";
    } catch (e) {
      err.textContent = "서버에 연결할 수 없습니다.";
    }
    err.hidden = false;
    btn.disabled = false;
  });
})();
