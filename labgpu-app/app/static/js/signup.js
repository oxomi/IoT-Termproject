(function () {
  const form = document.getElementById("signup-form");
  const err = document.getElementById("signup-error");
  const show = (msg) => { err.textContent = msg; err.hidden = false; };

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    err.hidden = true;
    if (form.password.value !== form.password2.value) return show("비밀번호가 서로 다릅니다.");
    const btn = form.querySelector("button");
    btn.disabled = true;
    const body = {
      username: form.username.value.trim(),
      password: form.password.value,
      email: form.email.value.trim() || null,
    };
    try {
      const res = await fetch("/api/v1/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify(body),
      });
      if (res.ok) { location.href = "/"; return; }
      const data = await res.json().catch(() => null);
      const emailBad = data?.error?.details?.some((d) => d.loc.includes("email"));
      show(emailBad ? "이메일 형식을 확인해 주세요." : (data?.error?.message || "가입에 실패했습니다."));
    } catch (e) {
      show("서버에 연결할 수 없습니다.");
    }
    btn.disabled = false;
  });
})();
