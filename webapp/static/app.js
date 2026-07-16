function getCookie(name) {
  const prefix = `${name}=`;
  const item = document.cookie.split("; ").find((entry) => entry.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

async function api(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (options.method && options.method !== "GET") headers["X-CSRF-Token"] = getCookie("csrf_token");
  const response = await fetch(url, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "请求失败，请稍后再试。");
  return data;
}

async function streamApi(url, payload, onEvent) {
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCookie("csrf_token"),
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || "请求失败，请稍后再试。");
  }
  if (!response.body) throw new Error("当前浏览器无法读取流式回复。");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";
    for (const line of lines) {
      if (!line.trim()) continue;
      const item = JSON.parse(line);
      if (item.type === "error") throw new Error(item.detail || "回复生成失败，请稍后再试。");
      onEvent(item);
    }
    if (done) break;
  }
  if (buffer.trim()) {
    const item = JSON.parse(buffer);
    if (item.type === "error") throw new Error(item.detail || "回复生成失败，请稍后再试。");
    onEvent(item);
  }
}

function showToast(message) {
  const toast = document.getElementById("toast");
  if (!toast) return;
  toast.textContent = message;
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 2600);
}

function setBusy(button, busy, text = "处理中……") {
  if (!button) return;
  if (busy) {
    button.dataset.original = button.textContent;
    button.textContent = text;
    button.disabled = true;
  } else {
    button.textContent = button.dataset.original || button.textContent;
    button.disabled = false;
  }
}

function appendMessage(role, text, pending = false) {
  document.getElementById("chat-empty")?.remove();
  const list = document.getElementById("message-list");
  const node = document.createElement("div");
  node.className = `message ${role}${pending ? " pending" : ""}`;
  const author = document.createElement("span");
  author.className = "message-author";
  author.textContent = role === "user" ? "你扮演的老人" : "Agent";
  const body = document.createElement("p");
  body.textContent = text;
  node.append(author, body);
  list.append(node);
  list.scrollTop = list.scrollHeight;
  return node;
}

document.addEventListener("DOMContentLoaded", () => {
  const page = document.body.dataset.page;

  if (page === "login") {
    const form = document.getElementById("invite-form");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector("button");
      const error = document.getElementById("form-error");
      error.textContent = "";
      setBusy(button, true, "正在验证……");
      try {
        await api("/api/session/invite", { method: "POST", body: JSON.stringify({ code: document.getElementById("invite-code").value }) });
        window.location.href = "/app";
      } catch (err) {
        error.textContent = err.message;
        setBusy(button, false);
      }
    });
  }

  if (page === "home") {
    const check = document.getElementById("consent-check");
    const consentButton = document.getElementById("consent-button");
    if (check) check.addEventListener("change", () => { consentButton.disabled = !check.checked; });
    if (consentButton) consentButton.addEventListener("click", async () => {
      setBusy(consentButton, true);
      try {
        await api("/api/consents", { method: "POST", body: JSON.stringify({ agreed: true }) });
        window.location.reload();
      } catch (err) {
        showToast(err.message);
        setBusy(consentButton, false);
      }
    });
    document.querySelectorAll("[data-mode]").forEach((button) => button.addEventListener("click", async () => {
      setBusy(button, true, "正在创建会话……");
      try {
        const result = await api("/api/conversations", { method: "POST", body: JSON.stringify({ mode: button.dataset.mode }) });
        window.location.href = `/conversations/${result.id}`;
      } catch (err) {
        showToast(err.message);
        setBusy(button, false);
      }
    }));
  }

  if (page === "scenario") {
    const shell = document.querySelector(".scenario-shell");
    const button = document.getElementById("confirm-scenario");
    button.addEventListener("click", async () => {
      setBusy(button, true, "正在进入角色……");
      try {
        await api(`/api/conversations/${shell.dataset.conversationId}/scenario/confirm`, { method: "POST", body: "{}" });
        window.location.reload();
      } catch (err) {
        showToast(err.message);
        setBusy(button, false);
      }
    });
  }

  if (page === "chat") {
    const shell = document.querySelector(".chat-shell");
    const form = document.getElementById("message-form");
    const input = document.getElementById("message-input");
    const count = document.getElementById("char-count");
    const list = document.getElementById("message-list");
    list.scrollTop = list.scrollHeight;
    document.getElementById("end-conversation")?.addEventListener("click", async () => {
      try {
        await api(`/api/conversations/${shell.dataset.conversationId}/end`, { method: "POST", body: "{}" });
        window.location.href = "/app";
      } catch (err) { showToast(err.message); }
    });
    document.getElementById("delete-conversation")?.addEventListener("click", async () => {
      if (!window.confirm("确定永久删除本次会话和全部审计记录吗？")) return;
      try {
        await api(`/api/conversations/${shell.dataset.conversationId}`, { method: "DELETE" });
        window.location.href = "/app";
      } catch (err) { showToast(err.message); }
    });
    if (!form) return;
    input.addEventListener("input", () => { count.textContent = `${input.value.length} / 2000`; });
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        form.requestSubmit();
      }
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const content = input.value.trim();
      if (!content) return;
      const button = form.querySelector("button");
      appendMessage("user", content);
      input.value = "";
      count.textContent = "0 / 2000";
      input.disabled = true;
      setBusy(button, true, "等待回复……");
      const pending = appendMessage("agent", "正在组织回复……", true);
      try {
        const payload = { content, idempotency_key: crypto.randomUUID() };
        if (shell.dataset.mode === "cbt") {
          let receivedText = false;
          await streamApi(
            `/api/conversations/${shell.dataset.conversationId}/messages/stream`,
            payload,
            (item) => {
              if (item.type === "delta") {
                if (!receivedText) {
                  pending.querySelector("p").textContent = "";
                  pending.classList.remove("pending");
                  pending.classList.add("streaming");
                  receivedText = true;
                }
                pending.querySelector("p").textContent += item.delta;
                list.scrollTop = list.scrollHeight;
              } else if (item.type === "done") {
                pending.classList.remove("pending", "streaming");
                if (item.safety_event) showToast("本轮触发了安全提示并已记录。");
              }
            },
          );
        } else {
          const result = await api(`/api/conversations/${shell.dataset.conversationId}/messages`, {
            method: "POST",
            body: JSON.stringify(payload),
          });
          pending.querySelector("p").textContent = result.reply;
          pending.classList.remove("pending");
          if (result.safety_event) showToast("本轮触发了安全提示并已记录。");
        }
      } catch (err) {
        pending.querySelector("p").textContent = `回复失败：${err.message}`;
        pending.classList.remove("pending");
        pending.classList.add("error-message");
      } finally {
        pending.classList.remove("streaming");
        input.disabled = false;
        input.focus();
        setBusy(button, false);
      }
    });
  }

  if (page === "admin-login") {
    const form = document.getElementById("admin-login-form");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector("button");
      const error = document.getElementById("form-error");
      error.textContent = "";
      setBusy(button, true, "正在登录……");
      try {
        await api("/api/admin/login", { method: "POST", body: JSON.stringify({ password: document.getElementById("admin-password").value }) });
        window.location.href = "/admin";
      } catch (err) {
        error.textContent = err.message;
        setBusy(button, false);
      }
    });
  }

  if (page === "admin-list") {
    const search = document.getElementById("admin-search");
    const mode = document.getElementById("mode-filter");
    const status = document.getElementById("status-filter");
    const date = document.getElementById("date-filter");
    const filter = () => {
      const query = search.value.trim().toLowerCase();
      document.querySelectorAll("#conversation-table tr").forEach((row) => {
        row.hidden = Boolean(
          (query && !row.dataset.search.toLowerCase().includes(query)) ||
          (mode.value && row.dataset.mode !== mode.value) ||
          (status.value && row.dataset.status !== status.value) ||
          (date.value && row.dataset.date !== date.value)
        );
      });
    };
    search.addEventListener("input", filter);
    mode.addEventListener("change", filter);
    status.addEventListener("change", filter);
    date.addEventListener("change", filter);
  }

  if (page === "admin-detail") {
    const button = document.getElementById("admin-delete");
    button?.addEventListener("click", async () => {
      if (!window.confirm("确定永久删除该会话、消息与审计事件吗？")) return;
      setBusy(button, true, "正在删除……");
      try {
        await api(`/api/admin/conversations/${button.dataset.conversationId}`, { method: "DELETE" });
        window.location.href = "/admin";
      } catch (err) {
        showToast(err.message);
        setBusy(button, false);
      }
    });
  }
});
