(() => {
  const { api, el, formatDate, labelize, statusBadge, priorityBadge, isStaff, requireUser, showToast } = window.TicketDesk;

  const params = new URLSearchParams(window.location.search);
  const ticketId = Number(params.get("id"));
  let currentUser = null;

  function showError(msg) {
    const box = document.getElementById("ticket-error");
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  function renderComments(comments) {
    const list = document.getElementById("comments-list");
    document.getElementById("comment-count").textContent = `${comments.length} message${comments.length === 1 ? "" : "s"}`;

    if (!comments.length) {
      list.replaceChildren(el("div", { className: "empty-state", style: "padding:18px 0;", textContent: "No replies yet." }));
      return;
    }

    list.replaceChildren(
      ...comments.map((comment) =>
        el("article", { className: `comment${comment.is_internal ? " internal" : ""}` }, [
          el("div", { className: "comment-header" }, [
            el("div", { style: "display:flex; align-items:center; gap:8px;" }, [
              el("span", { className: "comment-author", textContent: comment.author.full_name }),
              el("span", { className: `badge role-${comment.author.role}`, textContent: labelize(comment.author.role) }),
              comment.is_internal ? el("span", { className: "badge status-in_progress", textContent: "Internal Note" }) : null,
            ]),
            el("span", { className: "comment-time", textContent: formatDate(comment.created_at) }),
          ]),
          el("p", { className: "comment-body", textContent: comment.body }),
        ])
      )
    );
  }

  function renderTicket(ticket) {
    document.title = `${ticket.ticket_key} · TicketDesk`;
    document.getElementById("ticket-view").classList.remove("hidden");
    document.getElementById("detail-key").textContent = ticket.ticket_key;
    document.getElementById("detail-title").textContent = ticket.title;
    document.getElementById("detail-description").textContent = ticket.description;
    document.getElementById("detail-status-badge").replaceChildren(statusBadge(ticket.status));
    document.getElementById("detail-priority-badge").replaceChildren(priorityBadge(ticket.priority));

    document.getElementById("meta-requester").textContent = ticket.requester
      ? `${ticket.requester.full_name} (${ticket.requester.email})`
      : "Public visitor";
    document.getElementById("meta-assignee").textContent = ticket.assignee ? ticket.assignee.full_name : "Unassigned";
    document.getElementById("meta-category").textContent = labelize(ticket.category);
    document.getElementById("meta-created").textContent = formatDate(ticket.created_at);
    document.getElementById("meta-updated").textContent = formatDate(ticket.updated_at);
    document.getElementById("meta-resolved").textContent = formatDate(ticket.resolved_at);

    if (isStaff(currentUser)) {
      document.getElementById("edit-status").value = ticket.status;
      document.getElementById("edit-priority").value = ticket.priority;
      document.getElementById("edit-category").value = ticket.category;
      document.getElementById("edit-assignee").value = ticket.assignee ? String(ticket.assignee.id) : "";
    }

    renderComments(ticket.comments || []);
  }

  async function loadStaffOptions() {
    const users = await api("/users");
    const select = document.getElementById("edit-assignee");
    const options = [el("option", { value: "", textContent: "Unassigned" })];
    for (const user of users) {
      if (user.is_active && (user.role === "admin" || user.role === "agent")) {
        options.push(el("option", { value: String(user.id), textContent: `${user.full_name} (${user.role})` }));
      }
    }
    select.replaceChildren(...options);
  }

  (async () => {
    try {
      currentUser = await requireUser("tickets");
      if (!ticketId || Number.isNaN(ticketId)) {
        showError("Invalid or missing ticket ID.");
        return;
      }

      if (isStaff(currentUser)) {
        document.getElementById("staff-controls-card").classList.remove("hidden");
        document.getElementById("internal-note-wrap").classList.remove("hidden");
        await loadStaffOptions();
      }

      if (currentUser.role === "admin") {
        const delBtn = document.getElementById("delete-ticket-btn");
        delBtn.classList.remove("hidden");
        delBtn.addEventListener("click", async () => {
          if (!window.confirm("Delete this ticket permanently? This cannot be undone.")) return;
          try {
            await api(`/tickets/${ticketId}`, { method: "DELETE" });
            window.location.href = "/tickets";
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      }

      const ticket = await api(`/tickets/${ticketId}`);
      renderTicket(ticket);

      document.getElementById("staff-update-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const assigneeVal = document.getElementById("edit-assignee").value;
        try {
          const updated = await api(`/tickets/${ticketId}`, {
            method: "PATCH",
            body: {
              status: document.getElementById("edit-status").value,
              priority: document.getElementById("edit-priority").value,
              category: document.getElementById("edit-category").value,
              assignee_id: assigneeVal ? Number(assigneeVal) : null,
            },
          });
          renderTicket(updated);
          showToast("Ticket updated");
        } catch (err) {
          showToast(err.message, "error");
        }
      });

      document.getElementById("comment-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const bodyInput = document.getElementById("comment-body");
        const internalInput = document.getElementById("comment-internal");
        const btn = event.target.querySelector('button[type="submit"]');
        btn.disabled = true;
        try {
          await api(`/tickets/${ticketId}/comments`, {
            method: "POST",
            body: {
              body: bodyInput.value.trim(),
              is_internal: isStaff(currentUser) ? internalInput.checked : false,
            },
          });
          bodyInput.value = "";
          internalInput.checked = false;
          const refreshed = await api(`/tickets/${ticketId}`);
          renderTicket(refreshed);
          showToast("Comment added");
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          btn.disabled = false;
        }
      });
    } catch (err) {
      if (err && err.status && err.status !== 401) {
        showError(err.message);
      }
    }
  })();
})();
