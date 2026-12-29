/* Shared TicketDesk frontend utilities: API client, auth guard, safe DOM helpers, nav shell. */

window.TicketDesk = (() => {
  const THEME_KEY = "ticketdesk_theme";

  function applySavedTheme() {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") {
      document.documentElement.setAttribute("data-theme", saved);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme");
    const isDark = current !== "light";
    const next = isDark ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_KEY, next);
  }

  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value === null || value === undefined || value === false) continue;
      if (key === "className") {
        node.className = value;
      } else if (key === "textContent") {
        node.textContent = value;
      } else if (key.startsWith("on") && typeof value === "function") {
        node.addEventListener(key.slice(2).toLowerCase(), value);
      } else {
        node.setAttribute(key, value === true ? "" : String(value));
      }
    }
    const list = Array.isArray(children) ? children : [children];
    for (const child of list) {
      if (child === null || child === undefined || child === false) continue;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    }
    return node;
  }

  function showToast(message, kind = "ok") {
    let region = document.getElementById("toast-region");
    if (!region) {
      region = el("div", {
        id: "toast-region",
        className: "toast-region",
        "aria-live": "polite",
        role: "status",
      });
      document.body.appendChild(region);
    }
    const toast = el("div", { className: `toast ${kind}`, textContent: message });
    region.appendChild(toast);
    window.setTimeout(() => toast.remove(), 3500);
  }

  async function api(path, options = {}) {
    const fetchOpts = {
      method: options.method || "GET",
      credentials: "same-origin",
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers || {}),
      },
      ...(options.body !== undefined ? { body: JSON.stringify(options.body) } : {}),
    };

    const response = await fetch(`/api${path}`, fetchOpts);
    if (response.status === 401 && !options.allowUnauth) {
      const next = encodeURIComponent(window.location.pathname + window.location.search);
      window.location.href = `/admin/login?next=${next}`;
      throw new Error("Authentication required.");
    }
    if (response.status === 204) {
      return null;
    }

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (!response.ok) {
      const detail =
        data && typeof data.detail === "string"
          ? data.detail
          : data && Array.isArray(data.detail)
          ? data.detail.map((item) => item.msg || "Invalid input").join("; ")
          : `Request failed (${response.status})`;
      const err = new Error(detail);
      err.status = response.status;
      throw err;
    }
    return data;
  }

  function labelize(value) {
    return String(value || "")
      .replace(/_/g, " ")
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }

  function formatDate(iso) {
    if (!iso) return "—";
    const normalized = iso.endsWith("Z") ? iso : `${iso}Z`;
    const date = new Date(normalized);
    if (Number.isNaN(date.getTime())) return iso;
    return date.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function statusBadge(status) {
    return el("span", { className: `badge status-${status}`, textContent: labelize(status) });
  }

  function priorityBadge(priority) {
    return el("span", { className: `badge priority-${priority}`, textContent: labelize(priority) });
  }

  function roleBadge(role) {
    return el("span", { className: `badge role-${role}`, textContent: labelize(role) });
  }

  function isStaff(user) {
    return user && (user.role === "admin" || user.role === "agent");
  }

  function setupDialogLightDismiss(dialog) {
    if (!dialog) return;
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) {
        dialog.close();
      }
    });
  }

  async function requireUser(activePage) {
    const user = await api("/auth/me");
    renderNav(user, activePage);
    return user;
  }

  function renderNav(user, activePage) {
    const header = document.getElementById("app-header");
    if (!header) return;

    const links = [
      { id: "dashboard", href: "/admin", label: "Dashboard" },
      { id: "tickets", href: "/tickets", label: "Tickets" },
    ];
    if (user.role === "admin") {
      links.push({ id: "users", href: "/users", label: "Users" });
    }

    const nav = el(
      "div",
      { className: "topbar-inner" },
      [
        el("a", { href: "/admin", className: "brand" }, [
          el("span", { className: "brand-mark", textContent: "TD" }),
          el("span", { textContent: "TicketDesk" }),
        ]),
        el(
          "nav",
          { className: "nav-links", "aria-label": "Main navigation" },
          links.map((item) =>
            el("a", {
              href: item.href,
              className: `nav-link${activePage === item.id ? " active" : ""}`,
              textContent: item.label,
              "aria-current": activePage === item.id ? "page" : null,
            })
          )
        ),
        el("div", { className: "topbar-right" }, [
          el("a", { href: "/", className: "btn btn-ghost btn-sm", textContent: "Support portal" }),
          el("div", { className: "user-pill" }, [
            el("span", { className: "user-name", textContent: user.full_name }),
            el("span", { className: "user-role", textContent: user.role }),
          ]),
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            textContent: document.documentElement.getAttribute("data-theme") === "light" ? "Dark mode" : "Light mode",
            "aria-label": "Toggle light or dark theme",
            onclick: () => {
              toggleTheme();
              const button = header.querySelector('[aria-label="Toggle light or dark theme"]');
              button.textContent =
                document.documentElement.getAttribute("data-theme") === "light" ? "Dark mode" : "Light mode";
            },
          }),
          el("button", {
            type: "button",
            className: "btn btn-sm",
            textContent: "Sign out",
            onclick: async () => {
              await api("/auth/logout", { method: "POST", allowUnauth: true });
              window.location.href = "/admin/login";
            },
          }),
        ]),
      ]
    );
    header.className = "topbar";
    header.replaceChildren(nav);
  }

  function wireCreateTicketModal(onCreated) {
    const dialog = document.getElementById("create-ticket-dialog");
    const openBtn = document.getElementById("new-ticket-btn");
    const closeBtn = document.getElementById("create-ticket-close");
    const cancelBtn = document.getElementById("create-ticket-cancel");
    const form = document.getElementById("create-ticket-form");
    const errorBox = document.getElementById("create-ticket-error");

    if (!dialog || !form) return;
    setupDialogLightDismiss(dialog);

    const openModal = () => {
      errorBox.classList.add("hidden");
      errorBox.textContent = "";
      form.reset();
      dialog.showModal();
    };

    if (openBtn) openBtn.addEventListener("click", openModal);
    if (closeBtn) closeBtn.addEventListener("click", () => dialog.close());
    if (cancelBtn) cancelBtn.addEventListener("click", () => dialog.close());

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.classList.add("hidden");
      const formData = new FormData(form);
      const payload = {
        title: String(formData.get("title") || "").trim(),
        description: String(formData.get("description") || "").trim(),
        priority: String(formData.get("priority") || "medium"),
        category: String(formData.get("category") || "other"),
      };
      const submitBtn = form.querySelector('button[type="submit"]');
      submitBtn.disabled = true;
      try {
        const created = await api("/tickets", { method: "POST", body: payload });
        dialog.close();
        showToast(`Created ${created.ticket_key}`);
        if (onCreated) onCreated(created);
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.classList.remove("hidden");
      } finally {
        submitBtn.disabled = false;
      }
    });
  }

  applySavedTheme();

  return {
    api,
    el,
    showToast,
    labelize,
    formatDate,
    statusBadge,
    priorityBadge,
    roleBadge,
    isStaff,
    setupDialogLightDismiss,
    requireUser,
    wireCreateTicketModal,
    toggleTheme,
  };
})();
