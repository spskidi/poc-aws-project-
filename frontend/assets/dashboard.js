(() => {
  const { api, el, formatDate, statusBadge, priorityBadge, labelize, isStaff, requireUser, wireCreateTicketModal, showToast } = window.TicketDesk;

  function renderBars(containerId, counts, order, colors) {
    const container = document.getElementById(containerId);
    const total = Object.values(counts).reduce((sum, n) => sum + n, 0) || 1;
    const rows = order.map((key) => {
      const value = counts[key] || 0;
      const pct = Math.round((value / total) * 100);
      return el("div", { className: "bar-row" }, [
        el("div", { className: "bar-meta" }, [
          el("span", { textContent: labelize(key) }),
          el("strong", { textContent: `${value} (${pct}%)` }),
        ]),
        el("div", { className: "bar-track" }, [
          el("div", {
            className: "bar-fill",
            style: `width:${value === 0 ? 0 : Math.max(pct, 3)}%; background:${colors[key]};`,
          }),
        ]),
      ]);
    });
    container.replaceChildren(...rows);
  }

  function renderRecentTickets(items) {
    const tbody = document.getElementById("recent-tickets-body");
    if (!items.length) {
      tbody.replaceChildren(
        el("tr", {}, el("td", { colspan: "6", className: "empty-state", textContent: "No tickets yet. Create your first support request to get started." }))
      );
      return;
    }

    const rows = items.map((ticket) =>
      el("tr", {}, [
        el("td", {}, el("a", { href: `/ticket?id=${ticket.id}`, className: "ticket-key", textContent: ticket.ticket_key })),
        el("td", {}, el("a", { href: `/ticket?id=${ticket.id}`, className: "ticket-title-link", textContent: ticket.title })),
        el("td", {}, statusBadge(ticket.status)),
        el("td", {}, priorityBadge(ticket.priority)),
        el("td", { className: ticket.assignee ? "" : "muted", textContent: ticket.assignee ? ticket.assignee.full_name : "Unassigned" }),
        el("td", { className: "muted", textContent: formatDate(ticket.updated_at) }),
      ])
    );
    tbody.replaceChildren(...rows);
  }

  async function loadDashboard(user) {
    const subtitle = document.getElementById("dashboard-subtitle");
    subtitle.textContent = isStaff(user)
      ? "Overview of all IT support tickets across the organization"
      : "Overview of your submitted IT support requests";

    const [stats, recent] = await Promise.all([
      api("/tickets/stats"),
      api("/tickets?page=1&page_size=8"),
    ]);

    document.getElementById("kpi-total").textContent = String(stats.total);
    document.getElementById("kpi-open").textContent = String(stats.open_count);
    document.getElementById("kpi-unassigned").textContent = String(stats.unassigned_open);
    const resolvedTotal = (stats.by_status.resolved || 0) + (stats.by_status.closed || 0);
    document.getElementById("kpi-resolved").textContent = String(resolvedTotal);

    renderBars("status-bars", stats.by_status, ["open", "in_progress", "resolved", "closed"], {
      open: "var(--info)",
      in_progress: "var(--warn)",
      resolved: "var(--ok)",
      closed: "var(--text-subtle)",
    });

    renderBars("priority-bars", stats.by_priority, ["critical", "high", "medium", "low"], {
      critical: "var(--critical)",
      high: "var(--warn)",
      medium: "var(--info)",
      low: "var(--text-subtle)",
    });

    renderRecentTickets(recent.items);
  }

  (async () => {
    try {
      const user = await requireUser("dashboard");
      wireCreateTicketModal(() => loadDashboard(user));
      await loadDashboard(user);
    } catch (err) {
      if (err && err.status && err.status !== 401) {
        showToast(err.message, "error");
      }
    }
  })();
})();
