(() => {
  const { api, el, formatDate, labelize, statusBadge, priorityBadge, showToast, toggleTheme } = window.TicketDesk;
  const createForm = document.getElementById("public-ticket-form");
  const createError = document.getElementById("create-ticket-error");
  const trackForm = document.getElementById("track-ticket-form");
  const trackError = document.getElementById("tracking-error");
  const filtersForm = document.getElementById("public-filters-form");
  const pageSize = 10;
  let currentPage = 1;

  function setError(element, message) {
    element.textContent = message;
    element.classList.toggle("hidden", !message);
  }

  function renderStatus(ticket) {
    document.getElementById("status-ticket-key").textContent = ticket.ticket_key;
    document.getElementById("status-ticket-title").textContent = ticket.title;
    document.getElementById("status-ticket-badge").replaceChildren(statusBadge(ticket.status));
    document.getElementById("status-ticket-priority").textContent = labelize(ticket.priority);
    document.getElementById("status-ticket-category").textContent = labelize(ticket.category);
    document.getElementById("status-ticket-updated").textContent = formatDate(ticket.updated_at);
    document.getElementById("ticket-status").classList.remove("hidden");
  }

  async function loadStatus(trackingCode) {
    setError(trackError, "");
    try {
      const ticket = await api(`/public/tickets/${encodeURIComponent(trackingCode)}`, { allowUnauth: true });
      renderStatus(ticket);
    } catch (err) {
      document.getElementById("ticket-status").classList.add("hidden");
      setError(trackError, err.message);
    }
  }

  async function loadOverview() {
    const stats = await api("/public/tickets/stats", { allowUnauth: true });
    document.getElementById("metric-total").textContent = String(stats.total);
    document.getElementById("metric-open").textContent = String(stats.by_status.open || 0);
    document.getElementById("metric-in-progress").textContent = String(stats.by_status.in_progress || 0);
    document.getElementById("metric-resolved").textContent = String(stats.by_status.resolved || 0);
    document.getElementById("metric-closed").textContent = String(stats.by_status.closed || 0);
    document.getElementById("metric-critical").textContent = String(stats.by_priority.critical || 0);
    document.getElementById("metric-high").textContent = String(stats.by_priority.high || 0);
    document.getElementById("metric-medium").textContent = String(stats.by_priority.medium || 0);
    document.getElementById("metric-low").textContent = String(stats.by_priority.low || 0);
  }

  function buildTicketQuery() {
    const params = new URLSearchParams({ page: String(currentPage), page_size: String(pageSize) });
    const status = document.getElementById("filter-status").value;
    const priority = document.getElementById("filter-priority").value;
    const category = document.getElementById("filter-category").value;
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    if (category) params.set("category", category);
    return params.toString();
  }

  function renderTickets(tickets) {
    const list = document.getElementById("public-tickets-list");
    if (!tickets.length) {
      list.replaceChildren(el("div", {
        className: "empty-state",
        textContent: "No tickets match these filters.",
      }));
      return;
    }

    list.replaceChildren(...tickets.map((ticket) =>
      el("article", { className: "public-ticket-row" }, [
        el("div", { className: "public-ticket-summary" }, [
          el("span", { className: "ticket-key", textContent: ticket.ticket_key }),
          el("h3", { className: "public-ticket-title", textContent: ticket.title }),
          el("span", {
            className: "public-ticket-meta",
            textContent: `${labelize(ticket.category)} · Created ${formatDate(ticket.created_at)}`,
          }),
        ]),
        el("div", { className: "public-ticket-badges" }, [
          statusBadge(ticket.status),
          priorityBadge(ticket.priority),
        ]),
      ])
    ));
  }

  async function loadTickets() {
    const list = document.getElementById("public-tickets-list");
    try {
      const data = await api(`/public/tickets?${buildTicketQuery()}`, { allowUnauth: true });
      renderTickets(data.items);
      document.getElementById("public-ticket-count").textContent =
        `${data.total} ticket${data.total === 1 ? "" : "s"}`;
      document.getElementById("public-pagination-info").textContent =
        data.total ? `Page ${data.page} of ${data.pages}` : "0 tickets";
      document.getElementById("public-prev-btn").disabled = data.page <= 1;
      document.getElementById("public-next-btn").disabled = data.page >= data.pages;
    } catch (err) {
      list.replaceChildren(el("div", { className: "empty-state", textContent: err.message }));
      document.getElementById("public-ticket-count").textContent = "Unavailable";
    }
  }

  function setOverviewFilter(button) {
    filtersForm.reset();
    if (button.dataset.filterStatus) {
      document.getElementById("filter-status").value = button.dataset.filterStatus;
    } else if (button.dataset.filterPriority) {
      document.getElementById("filter-priority").value = button.dataset.filterPriority;
    }
    document.querySelectorAll(".overview-metric").forEach((metric) => {
      metric.setAttribute("aria-pressed", String(metric === button));
    });
    currentPage = 1;
    loadTickets();
    document.getElementById("tickets").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  createForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setError(createError, "");
    const formData = new FormData(createForm);
    const button = createForm.querySelector('button[type="submit"]');
    button.disabled = true;
    try {
      const ticket = await api("/public/tickets", {
        method: "POST",
        allowUnauth: true,
        body: {
          title: String(formData.get("title") || "").trim(),
          description: String(formData.get("description") || "").trim(),
          category: String(formData.get("category") || "other"),
          priority: String(formData.get("priority") || "medium"),
        },
      });
      document.getElementById("created-ticket-key").textContent = ticket.ticket_key;
      document.getElementById("created-tracking-code").textContent = ticket.tracking_code;
      document.getElementById("ticket-created").classList.remove("hidden");
      document.getElementById("tracking-code").value = ticket.tracking_code;
      createForm.reset();
      await Promise.all([loadStatus(ticket.tracking_code), loadOverview(), loadTickets()]);
      document.getElementById("ticket-created").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
      setError(createError, err.message);
    } finally {
      button.disabled = false;
    }
  });

  trackForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    await loadStatus(document.getElementById("tracking-code").value.trim());
  });

  filtersForm.addEventListener("submit", (event) => {
    event.preventDefault();
    currentPage = 1;
    document.querySelectorAll(".overview-metric").forEach((metric) => metric.setAttribute("aria-pressed", "false"));
    loadTickets();
  });

  document.getElementById("clear-filters-btn").addEventListener("click", () => {
    filtersForm.reset();
    currentPage = 1;
    document.querySelectorAll(".overview-metric").forEach((metric) => {
      metric.setAttribute("aria-pressed", String(metric.hasAttribute("data-filter-all")));
    });
    loadTickets();
  });

  document.getElementById("public-prev-btn").addEventListener("click", () => {
    if (currentPage > 1) {
      currentPage -= 1;
      loadTickets();
    }
  });

  document.getElementById("public-next-btn").addEventListener("click", () => {
    currentPage += 1;
    loadTickets();
  });

  document.querySelectorAll(".overview-metric").forEach((metric) => {
    metric.addEventListener("click", () => setOverviewFilter(metric));
  });

  const themeButton = document.getElementById("theme-toggle");
  themeButton.textContent =
    document.documentElement.getAttribute("data-theme") === "light" ? "Dark mode" : "Light mode";
  themeButton.addEventListener("click", () => {
    toggleTheme();
    themeButton.textContent =
      document.documentElement.getAttribute("data-theme") === "light" ? "Dark mode" : "Light mode";
  });

  Promise.all([loadOverview(), loadTickets()]).catch((err) => showToast(err.message, "error"));
})();
