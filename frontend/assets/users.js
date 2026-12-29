(() => {
  const { api, el, roleBadge, requireUser, setupDialogLightDismiss, showToast } = window.TicketDesk;
  let currentUser = null;

  function showError(msg) {
    const box = document.getElementById("users-error");
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  async function loadUsers() {
    const tbody = document.getElementById("users-body");
    const users = await api("/users");
    tbody.replaceChildren(
      ...users.map((user) => {
        const isSelf = user.id === currentUser.id;
        const roleSelect = el(
          "select",
          {
            className: "select",
            style: "padding:4px 8px; width:auto;",
            disabled: isSelf,
            "aria-label": `Role for ${user.username}`,
            onchange: async () => {
              try {
                await api(`/users/${user.id}`, { method: "PATCH", body: { role: roleSelect.value } });
                showToast(`Updated role for ${user.username}`);
                await loadUsers();
              } catch (err) {
                showToast(err.message, "error");
                roleSelect.value = user.role;
              }
            },
          },
          [
            el("option", { value: "requester", textContent: "Requester", selected: user.role === "requester" }),
            el("option", { value: "agent", textContent: "Agent", selected: user.role === "agent" }),
            el("option", { value: "admin", textContent: "Admin", selected: user.role === "admin" }),
          ]
        );

        const toggleBtn = el("button", {
          type: "button",
          className: "btn btn-sm",
          disabled: isSelf,
          textContent: user.is_active ? "Deactivate" : "Activate",
          onclick: async () => {
            try {
              await api(`/users/${user.id}`, { method: "PATCH", body: { is_active: !user.is_active } });
              showToast(`${user.is_active ? "Deactivated" : "Activated"} ${user.username}`);
              await loadUsers();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        });

        return el("tr", {}, [
          el("td", { style: "font-weight:500;", textContent: user.full_name }),
          el("td", { className: "ticket-key", textContent: user.username }),
          el("td", { textContent: user.email }),
          el("td", {}, roleBadge(user.role)),
          el("td", {}, el("span", { className: `badge ${user.is_active ? "status-resolved" : "status-closed"}`, textContent: user.is_active ? "Active" : "Inactive" })),
          el("td", {}, el("div", { style: "display:flex; gap:8px; align-items:center;" }, [roleSelect, toggleBtn])),
        ]);
      })
    );
  }

  (async () => {
    try {
      currentUser = await requireUser("users");
      if (currentUser.role !== "admin") {
        showError("Only administrators can manage users.");
        document.getElementById("new-user-btn").disabled = true;
        document.getElementById("users-body").replaceChildren(
          el("tr", {}, el("td", { colspan: "6", className: "empty-state", textContent: "Access denied." }))
        );
        return;
      }

      const dialog = document.getElementById("create-user-dialog");
      const form = document.getElementById("create-user-form");
      const errBox = document.getElementById("create-user-error");
      setupDialogLightDismiss(dialog);

      document.getElementById("new-user-btn").addEventListener("click", () => {
        errBox.classList.add("hidden");
        form.reset();
        dialog.showModal();
      });
      document.getElementById("create-user-close").addEventListener("click", () => dialog.close());
      document.getElementById("create-user-cancel").addEventListener("click", () => dialog.close());

      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        errBox.classList.add("hidden");
        const fd = new FormData(form);
        const btn = form.querySelector('button[type="submit"]');
        btn.disabled = true;
        try {
          await api("/users", {
            method: "POST",
            body: {
              full_name: String(fd.get("full_name") || "").trim(),
              username: String(fd.get("username") || "").trim(),
              email: String(fd.get("email") || "").trim(),
              role: String(fd.get("role") || "agent"),
              password: String(fd.get("password") || ""),
            },
          });
          dialog.close();
          showToast("User created");
          await loadUsers();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        } finally {
          btn.disabled = false;
        }
      });

      await loadUsers();
    } catch (err) {
      if (err && err.status && err.status !== 401) {
        showError(err.message);
      }
    }
  })();
})();
