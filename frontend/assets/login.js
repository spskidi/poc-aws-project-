(() => {
  const { api } = window.TicketDesk;
  const loginForm = document.getElementById("login-form");
  const errorBox = document.getElementById("auth-error");

  function setError(msg) {
    if (!msg) {
      errorBox.classList.add("hidden");
      errorBox.textContent = "";
      return;
    }
    errorBox.textContent = msg;
    errorBox.classList.remove("hidden");
  }

  function nextUrl() {
    const raw = new URLSearchParams(window.location.search).get("next");
    return raw && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/admin";
  }

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setError("");
    const fd = new FormData(loginForm);
    const btn = loginForm.querySelector('button[type="submit"]');
    btn.disabled = true;
    try {
      await api("/auth/login", {
        method: "POST",
        allowUnauth: true,
        body: {
          username: String(fd.get("username") || "").trim(),
          password: String(fd.get("password") || ""),
        },
      });
      window.location.href = nextUrl();
    } catch (err) {
      setError(err.message);
    } finally {
      btn.disabled = false;
    }
  });

  api("/auth/me", { allowUnauth: true })
    .then(() => {
      window.location.replace(nextUrl());
    })
    .catch(() => {});
})();
