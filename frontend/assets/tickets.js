(() => {
  const { api, el, formatDate, labelize, statusBadge, priorityBadge, requireUser, wireCreateTicketModal } = window.TicketDesk;

  let currentPage = 1;
  const pageSize = 15;

  function buildQuery() {
    const params = new URLSearchParams();
    params.set("page", String(currentPage));
    params.set("page_size", String(pageSize));
    const q = document.getElementById("filter-q").value.trim();
    const status = document.getElementById("filter-status").value;
    const priority = document.getElementById("filter-priority").value;
    const category = document.getElementById("filter-category").value;
    if (q) params.set("q", q);
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    if (category) params.set("category", category);
    return params.toString();
  }

  async function loadTickets() {
    const tbody = document.getElementById("tickets-body");
    const data = await api(`/tickets?${buildQuery()}`);

    if (!data.items.length) {
      tbody.replaceChildren(
        el("tr", {}, el("td", { colspan: "8", className: "empty-state", textContent: "No tickets match your current filters." }))
      );
    } else {
      tbody.replaceChildren(
        ...data.items.map((ticket) =>
          el("tr", {}, [
            el("td", {}, el("a", { href: `/ticket?id=${ticket.id}`, className: "ticket-key", textContent: ticket.ticket_key })),
            el("td", {}, el("a", { href: `/ticket?id=${ticket.id}`, className: "ticket-title-link", textContent: ticket.title })),
            el("td", {}, statusBadge(ticket.status)),
            el("td", {}, priorityBadge(ticket.priority)),
            el("td", { textContent: labelize(ticket.category) }),
            el("td", { textContent: ticket.requester ? ticket.requester.full_name : "Public visitor" }),
            el("td", { className: ticket.assignee ? "" : "muted", textContent: ticket.assignee ? ticket.assignee.full_name : "Unassigned" }),
            el("td", { className: "muted", textContent: formatDate(ticket.updated_at) }),
          ])
        )
      );
    }

    document.getElementById("pagination-info").textContent =
      data.total === 0
        ? "0 tickets"
        : `Page ${data.page} of ${data.pages} · ${data.total} ticket${data.total === 1 ? "" : "s"}`;
    document.getElementById("prev-page-btn").disabled = data.page <= 1;
    document.getElementById("next-page-btn").disabled = data.page >= data.pages;
  }

  (async () => {
    try {
      await requireUser("tickets");

      document.getElementById("filters-form").addEventListener("submit", (event) => {
        event.preventDefault();
        currentPage = 1;
        loadTickets();
      });

      document.getElementById("clear-filters-btn").addEventListener("click", () => {
        document.getElementById("filters-form").reset();
        currentPage = 1;
        loadTickets();
      });

      document.getElementById("prev-page-btn").addEventListener("click", () => {
        if (currentPage > 1) {
          currentPage -= 1;
          loadTickets();
        }
      });

      document.getElementById("next-page-btn").addEventListener("click", () => {
        currentPage += 1;
        loadTickets();
      });

      wireCreateTicketModal(() => {
        currentPage = 1;
        loadTickets();
      });

      await loadTickets();
    } catch {
      // Redirect handled
    }
  })();
})();
