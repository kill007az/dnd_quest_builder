// Campaign Architect — sidebar chat + Prefab iframe orchestrator.

const sidebar = document.getElementById("sidebar");
const resizer = document.getElementById("resizer");
const history = document.getElementById("history");
const form = document.getElementById("chat-form");
const input = document.getElementById("chat-input");
const sendBtn = document.getElementById("send-btn");
const clearBtn = document.getElementById("clear-btn");
const status = document.getElementById("status");
const thinking = document.getElementById("thinking");
const frame = document.getElementById("dyn-frame");

// ── resizable sidebar ─────────────────────────────────────────────
let dragging = false;
resizer.addEventListener("mousedown", () => {
  dragging = true;
  document.body.style.userSelect = "none";
});
window.addEventListener("mouseup", () => {
  dragging = false;
  document.body.style.userSelect = "";
});
window.addEventListener("mousemove", (e) => {
  if (!dragging) return;
  const w = Math.min(Math.max(e.clientX, 240), window.innerWidth * 0.6);
  sidebar.style.width = w + "px";
});

// ── transcript renderer ───────────────────────────────────────────
function renderTranscript(transcript) {
  history.innerHTML = "";
  for (const m of transcript) {
    const div = document.createElement("div");
    div.className = "msg " + m.role;

    const head = document.createElement("div");
    head.className = "msg-head";
    head.textContent = m.role === "user" ? "you" : "agent";
    div.appendChild(head);

    // ── 1. Per-step thoughts (rendered FIRST, above the reply) ─────
    if (m.thoughts && m.thoughts.length) {
      const tb = document.createElement("div");
      tb.className = "thought-box";

      const thead = document.createElement("div");
      thead.className = "thought-head";
      thead.textContent = "🧠 agent thoughts (" + m.thoughts.length + " step" +
                          (m.thoughts.length > 1 ? "s" : "") + ")";
      tb.appendChild(thead);

      for (const t of m.thoughts) {
        const step = document.createElement("div");
        step.className = "thought-step";

        const tag = document.createElement("span");
        tag.className = "thought-tag";
        tag.textContent = "step " + t.step;
        step.appendChild(tag);

        if (t.text) {
          const txt = document.createElement("div");
          txt.className = "thought-text";
          txt.textContent = t.text;
          step.appendChild(txt);
        }

        if (t.tool_calls_planned && t.tool_calls_planned.length) {
          const plan = document.createElement("div");
          plan.className = "thought-plan";
          plan.textContent = "→ " + t.tool_calls_planned.join(", ");
          step.appendChild(plan);
        }

        tb.appendChild(step);
      }
      div.appendChild(tb);
    }

    // ── 2. Final reply text (model's last message) ─────────────────
    const body = document.createElement("div");
    body.className = "msg-body";
    body.textContent = m.text || (m.role === "assistant" ? "(rendered widgets)" : "");
    div.appendChild(body);

    // ── 3. Tool calls executed this turn ───────────────────────────
    if (m.tool_calls && m.tool_calls.length) {
      const ul = document.createElement("ul");
      ul.className = "tool-list";
      for (const tc of m.tool_calls) {
        const li = document.createElement("li");
        li.textContent = tc.summary;
        ul.appendChild(li);
      }
      div.appendChild(ul);
    }

    // ── 4. Final render plan (widgets + reasoning) ─────────────────
    if (m.plan && m.plan.widgets && m.plan.widgets.length) {
      const pb = document.createElement("div");
      pb.className = "plan-box";

      const phead = document.createElement("div");
      phead.className = "plan-head";
      phead.textContent =
        "▸ render plan (" + m.plan.widgets.length + " widget" +
        (m.plan.widgets.length > 1 ? "s, stacked" : "") + ")";
      pb.appendChild(phead);

      const wlist = document.createElement("ol");
      wlist.className = "plan-widgets";
      for (const w of m.plan.widgets) {
        const li = document.createElement("li");
        li.textContent = w.widget;
        wlist.appendChild(li);
      }
      pb.appendChild(wlist);

      const reason = document.createElement("div");
      reason.className = "plan-reasoning";
      reason.textContent = m.plan.reasoning || "";
      pb.appendChild(reason);

      div.appendChild(pb);
    }

    history.appendChild(div);
  }
  history.scrollTop = history.scrollHeight;
}

// ── chat send ─────────────────────────────────────────────────────
function appendPendingUser(message) {
  const div = document.createElement("div");
  div.className = "msg user pending";
  div.dataset.pending = "1";
  const head = document.createElement("div");
  head.className = "msg-head";
  head.textContent = "you";
  div.appendChild(head);
  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = message;
  div.appendChild(body);
  history.appendChild(div);
  history.scrollTop = history.scrollHeight;
}

async function send(message) {
  sendBtn.disabled = true;
  appendPendingUser(message);
  thinking.hidden = false;
  status.textContent = "";
  try {
    const r = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = await r.json();
    renderTranscript(data.transcript);
    if (data.has_html) {
      // Cache-bust the iframe so /current is re-fetched
      frame.src = "/current?t=" + Date.now();
    }
    status.textContent = "";
  } catch (err) {
    status.textContent = "error: " + err.message;
  } finally {
    thinking.hidden = true;
    sendBtn.disabled = false;
    input.focus();
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";
  send(msg);
});

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    form.requestSubmit();
  }
});

// ── clear all ─────────────────────────────────────────────────────
clearBtn.addEventListener("click", async () => {
  if (!confirm("Clear chat, blueprint, AND runtime state? This cannot be undone.")) return;
  await fetch("/clear", { method: "POST" });
  history.innerHTML = "";
  frame.src = "/current?t=" + Date.now();
  status.textContent = "cleared.";
  setTimeout(() => (status.textContent = ""), 1500);
});

// ── boot: hydrate from existing transcript ────────────────────────
(async () => {
  try {
    const r = await fetch("/transcript");
    if (r.ok) {
      const d = await r.json();
      renderTranscript(d.transcript || []);
    }
  } catch {}
})();
