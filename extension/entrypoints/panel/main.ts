import "./style.css";
import { browser } from "wxt/browser";

import type {
  FillPlan as Plan,
  Proposal,
  Sensitivity,
  Unresolved,
} from "../../lib/protocol";

type Role = "user" | "assistant" | "system";

type Settings = { token: string; port: number };

// Connection state
let modelConnected = false;
let userDisconnected = false;

// Missing profile values asked one at a time in chat
type Question = {
  field_id: string;
  label: string;
  key: string;
  kind: string;
  reason: string;
  options: string[];
};
let pendingQuestions: Question[] = [];

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) throw new Error("Missing #app");

app.innerHTML = `
  <div class="app">
    <header class="top">
      <div class="brand"><span class="logo">mp</span><span>micro pen</span></div>
      <div class="top-right">
        <span id="status" class="status" data-status="idle" title="Not connected">●</span>
        <button id="settings-btn" class="ghost" type="button" title="Connection settings">⚙ Settings</button>
      </div>
    </header>
    <div class="model-bar">
      <button id="model-btn" class="model-chip" type="button" title="Current model — click to switch">
        <span id="model-dot" class="model-dot" data-connected="false">○</span>
        <span id="model-name" class="model-name">No model connected</span>
        <span id="model-device" class="model-badge" hidden></span>
        <span class="model-switch">Switch ▾</span>
      </button>
    </div>
    <main id="messages" class="messages"></main>
    <form id="composer" class="composer">
      <input id="chat-input" autocomplete="off" placeholder="Type /help for commands..." spellcheck="false" />
    </form>
  </div>
  <div id="settings" class="overlay hidden">
    <div class="sheet">
      <h2>Connect to the daemon</h2>
      <p class="muted">Start the local daemon in a terminal:<br /><code>micro-pen serve</code><br />Then paste the pairing token it prints.</p>
      <label>Pairing token <input id="token" type="password" autocomplete="off" spellcheck="false" /></label>
      <div id="settings-status" class="muted"></div>
      <div class="row">
        <button id="save-settings" class="primary" type="button">Save and connect</button>
        <button id="close-settings" class="ghost" type="button">Close</button>
      </div>
      <hr />
      <div id="profile-info" class="muted"></div>
    </div>
  </div>
  <div id="disconnect-overlay" class="overlay hidden">
    <div class="sheet">
      <h2>Disconnect from model?</h2>
      <p class="muted">Disconnecting will disable form filling and model chat. You can reconnect anytime.</p>
      <div class="row">
        <button id="confirm-disconnect" class="primary" type="button">Disconnect</button>
        <button id="cancel-disconnect" class="ghost" type="button">Cancel</button>
      </div>
    </div>
  </div>
  <div id="model-overlay" class="overlay hidden">
    <div class="sheet">
      <h2>Switch model</h2>
      <p class="muted">Choose the local model micro pen uses for chat and form filling.</p>
      <div id="model-list" class="model-list"></div>
      <div class="row">
        <button id="close-models" class="ghost" type="button">Close</button>
      </div>
    </div>
  </div>
`;

function byId<T extends HTMLElement>(id: string): T {
  const element = document.getElementById(id);
  if (!element) throw new Error(`Missing #${id}`);
  return element as T;
}

function make<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className?: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function send(message: Record<string, unknown>): Promise<any> {
  const response = await browser.runtime.sendMessage({ namespace: "micropen", ...message });
  if (!response) throw new Error("The extension worker did not answer.");
  if (response.ok === false) throw new Error(String(response.error || "Request failed."));
  return response;
}

const messages = byId<HTMLDivElement>("messages");
const tokenInput = byId<HTMLInputElement>("token");
const settingsOverlay = byId<HTMLDivElement>("settings");
const settingsStatus = byId<HTMLDivElement>("settings-status");
const profileInfo = byId<HTMLDivElement>("profile-info");
const chatInput = byId<HTMLInputElement>("chat-input");
const disconnectOverlay = byId<HTMLDivElement>("disconnect-overlay");
const confirmDisconnectBtn = byId<HTMLButtonElement>("confirm-disconnect");
const cancelDisconnectBtn = byId<HTMLButtonElement>("cancel-disconnect");
const modelDot = byId<HTMLSpanElement>("model-dot");
const modelName = byId<HTMLSpanElement>("model-name");
const modelDevice = byId<HTMLSpanElement>("model-device");
const modelOverlay = byId<HTMLDivElement>("model-overlay");
const modelList = byId<HTMLDivElement>("model-list");
const closeModelsBtn = byId<HTMLButtonElement>("close-models");

function scrollDown(): void {
  requestAnimationFrame(() => {
    messages.scrollTop = messages.scrollHeight;
  });
}

function addMessage(role: Role, html: string): HTMLDivElement {
  const node = make("div", `msg ${role}`);
  node.innerHTML = html;
  messages.append(node);
  scrollDown();
  return node;
}

function setStatus(status: string, detail = ""): void {
  const dot = byId<HTMLSpanElement>("status");
  dot.dataset.status = status;
  dot.title = detail || status;
}

function openSettings(): void {
  settingsOverlay.classList.remove("hidden");
}

function closeSettings(): void {
  settingsOverlay.classList.add("hidden");
}

function shortKey(key: string): string {
  return key.split(".").slice(-2).join(".");
}

async function loadProfile(): Promise<void> {
  try {
    const result = await send({ kind: "profile" });
    const profile = result.profile;
    profileInfo.textContent = `${profile.name || "No name yet"} · ${profile.facts} facts`;
  } catch (error) {
    profileInfo.textContent = errorMessage(error);
  }
}

// ===== Command System =====

type CommandHandler = (args: string[]) => Promise<void>;

interface Command {
  name: string;
  aliases: string[];
  description: string;
  usage: string;
  handler: CommandHandler;
}

const commands = new Map<string, Command>();

function registerCommand(cmd: Command): void {
  commands.set(cmd.name, cmd);
  for (const alias of cmd.aliases) {
    commands.set(alias, cmd);
  }
}

function formatHelp(): string {
  const lines = ["<b>Available commands:</b>"];
  const seen = new Set<string>();
  for (const cmd of commands.values()) {
    if (seen.has(cmd.name)) continue;
    seen.add(cmd.name);
    const aliases = cmd.aliases.length ? ` (${cmd.aliases.join(", ")})` : "";
    lines.push(`<code>/${cmd.name}${cmd.usage}</code>${aliases} — ${cmd.description}`);
  }
  lines.push("", "<i>Tip: type <code>/help</code> anytime to see this.</i>");
  return lines.join("<br>");
}

async function executeCommand(input: string): Promise<void> {
  const trimmed = input.trim();
  if (pendingQuestions.length > 0) {
    const lowered = trimmed.toLowerCase();
    if (lowered === "/skip" || lowered === "/cancel") {
      await answerPendingQuestion(trimmed);
      return;
    }
    if (!trimmed.startsWith("/")) {
      await answerPendingQuestion(trimmed);
      return;
    }
    clearPendingQuestions();
  }

  if (!trimmed.startsWith("/")) {
    await handleChat(trimmed);
    return;
  }

  const parts = trimmed.slice(1).split(/\s+/);
  const name = parts[0].toLowerCase();
  const args = parts.slice(1);

  const cmd = commands.get(name);
  if (!cmd) {
    addMessage("system", `Unknown command: <code>/${name}</code>. Type <code>/help</code> for commands.`);
    return;
  }

  try {
    await cmd.handler(args);
  } catch (error) {
    addMessage("system", `Command failed: ${errorMessage(error)}`);
  }
}

function clearPendingQuestions(): void {
  pendingQuestions = [];
  chatInput.placeholder = "Type /help for commands...";
}

function startQuestions(items: Unresolved[]): void {
  const questions = items
    .filter(
      (item) =>
        item.askable &&
        item.key &&
        !["file", "password"].includes(item.kind) &&
        !item.reason.toLowerCase().includes("blocked") &&
        !item.reason.toLowerCase().includes("consent"),
    )
    .map((item) => ({
      field_id: item.field_id,
      label: item.label || item.field_id,
      key: item.key as string,
      kind: item.kind,
      reason: item.reason,
      options: item.options || [],
    }));
  if (questions.length === 0) return;
  pendingQuestions = questions;
  askNextQuestion();
}

function askNextQuestion(): void {
  const question = pendingQuestions[0];
  if (!question) return;
  const options =
    question.kind === "checkbox"
      ? `<br><span class="muted">Answer yes or no.</span>`
      : question.options.length
        ? `<br><span class="muted">Options: ${escapeHtml(question.options.join(", "))}</span>`
        : "";
  addMessage(
    "assistant",
    `What should I put for <b>${escapeHtml(question.label)}</b>?${options}<br>` +
      `<span class="muted">I will save it to your profile for future forms. ` +
      `Type <code>/skip</code> to leave it blank or <code>/cancel</code> to stop.</span>`,
  );
  chatInput.placeholder = `Answer for ${question.label}...`;
  chatInput.focus();
}

async function answerPendingQuestion(text: string): Promise<void> {
  const trimmed = text.trim();
  if (trimmed.toLowerCase() === "/cancel") {
    clearPendingQuestions();
    addMessage("system", "Stopped asking for details.");
    return;
  }

  const question = pendingQuestions[0];
  if (!question) return;

  if (trimmed.toLowerCase() === "/skip") {
    pendingQuestions.shift();
    addMessage("system", `Skipped ${escapeHtml(question.label)}.`);
    if (pendingQuestions.length > 0) {
      askNextQuestion();
    } else {
      chatInput.placeholder = "Type /help for commands...";
      addMessage("system", "Refilling the form with your updated profile...");
      await runFill([], false);
    }
    return;
  }

  let value: string | boolean = trimmed;
  if (question.kind === "checkbox") {
    if (/^(y|yes|true|on|1)$/i.test(trimmed)) value = true;
    else if (/^(n|no|false|off|0)$/i.test(trimmed)) value = false;
  }

  try {
    await send({ kind: "profile.set", key: question.key, value });
    pendingQuestions.shift();
    addMessage(
      "assistant",
      `Saved <b>${escapeHtml(question.label)}</b> to your profile.`,
    );
    await loadProfile();
  } catch (error) {
    addMessage("system", `Could not save that answer: ${errorMessage(error)}`);
    return;
  }

  if (pendingQuestions.length > 0) {
    askNextQuestion();
    return;
  }

  chatInput.placeholder = "Type /help for commands...";
  addMessage("system", "Refilling the form with your updated profile...");
  await runFill([], false);
}

// ===== Command Implementations =====

async function cmdHelp(): Promise<void> {
  addMessage("assistant", formatHelp());
}

async function cmdInit(args: string[]): Promise<void> {
  const force = args.includes("--force") || args.includes("-f");
  const demo = args.includes("--demo");
  addMessage("system", "Creating profile...");
  try {
    const result = await send({ kind: "init", demo, force });
    addMessage("assistant", `Profile created: ${result.path}`);
    await loadProfile();
  } catch (error) {
    addMessage("system", `Failed: ${errorMessage(error)}`);
  }
}

async function cmdFill(args: string[]): Promise<void> {
  clearPendingQuestions();
  await runFill(args, true);
}

async function runFill(args: string[], autoPrompt: boolean): Promise<void> {
  if (!modelConnected) {
    addMessage("system", "Model disconnected. Use <code>/connect</code> to reconnect.");
    return;
  }
  const useAttachments = args.includes("--attachments") || args.includes("-a");
  void useAttachments;

  try {
    addMessage("system", "Collecting form fields...");
    const collected = await send({ kind: "collect" });
    const snapshot = collected.snapshot;
    const fields = snapshot?.fields?.length ?? 0;

    if (fields === 0) {
      addMessage("assistant", "No form fields found on this page.");
      return;
    }

    addMessage("system", `Found ${fields} fields on ${snapshot.title || snapshot.url}.`);
    addMessage("assistant", "Preparing values from your profile...");

    const planned = await send({ kind: "plan", snapshot });
    const plan = planned.plan as Plan;

    if (plan.proposals.length === 0 && plan.unresolved.length === 0) {
      addMessage("assistant", "Nothing I could prepare for this page.");
      return;
    }
    renderPlan(plan);
    if (autoPrompt) {
      const askable = plan.unresolved.filter(
        (item) => item.askable && item.key && !["file", "password"].includes(item.kind),
      );
      if (askable.length > 0) startQuestions(askable);
    }
  } catch (error) {
    addMessage("system", `Could not read this page: ${errorMessage(error)}`);
    if (String(errorMessage(error)).toLowerCase().includes("token")) openSettings();
  }
}

async function cmdModel(args: string[]): Promise<void> {
  const sub = args[0]?.toLowerCase();
  
  if (!sub || sub === "list" || sub === "current") {
    try {
      const result = await refreshModelStatus();
      const active = result.active;
      if (sub === "current") {
        if (!active) {
          addMessage("assistant", "No model connected.");
        } else {
          const dev = deviceLabel(active.device);
          addMessage(
            "assistant",
            `Current model: <b>${escapeHtml(active.label || active.id)}</b>` +
              ` (${escapeHtml(active.id)})` +
              (active.runtime_name ? ` on ${escapeHtml(active.runtime_name)}` : "") +
              (dev ? ` · ${escapeHtml(dev)}` : ""),
          );
        }
        return;
      }
      const models = result.models;
      let html = `<b>Current model:</b> ${
        active
          ? `${escapeHtml(active.label || active.id)}${deviceLabel(active.device) ? ` (${escapeHtml(deviceLabel(active.device))})` : ""}`
          : "none"
      }<br><b>Models:</b>`;
      if (!models.length) {
        addMessage("assistant", html + " none. Use <code>/model download &lt;key&gt;</code>.");
        return;
      }
      html += "<ul>";
      for (const m of models) {
        const dev = deviceLabel(m.device);
        const activeMark = m.active ? " <b>(active)</b>" : "";
        const installed = m.installed === false ? " — not installed" : "";
        html += `<li>${escapeHtml(m.label || m.id)} [${escapeHtml(m.id)}] ${dev ? `${escapeHtml(dev)} ` : ""}${m.managed ? "" : "(runtime)"}${activeMark}${installed}</li>`;
      }
      html += "</ul>";
      addMessage("assistant", html);
    } catch (error) {
      addMessage("system", `Could not load models: ${errorMessage(error)}`);
    }
    return;
  }

  if (sub === "runtimes") {
    const result = await send({ kind: "runtime.list", include_cloud: true });
    const runtimes = result.runtimes as Array<{kind: string; name: string; base_url: string; device?: string; models: string[]; requires_warning: boolean}>;
    if (!runtimes.length) {
      addMessage("assistant", "No runtimes detected. Install Ollama, LM Studio, or llama.cpp server.");
      return;
    }
    let html = "<b>Available runtimes:</b><ul>";
    for (const r of runtimes) {
      const warn = r.requires_warning ? " ⚠️ <i>cloud</i>" : "";
      html += `<li>${r.kind}: ${r.name} at ${r.base_url} (${r.device || "unknown"})${warn}`;
      if (r.models.length) html += ` — models: ${r.models.slice(0,3).join(", ")}${r.models.length>3?"...":""}`;
      html += "</li>";
    }
    html += "</ul>";
    addMessage("assistant", html);
    return;
  }

  if (sub === "download") {
    const key = args[1];
    if (!key) {
      addMessage("system", "Usage: <code>/model download &lt;key&gt;</code>");
      return;
    }
    addMessage("system", `Downloading ${key}...`);
    try {
      const result = await send({ kind: "model.download", key });
      if (result.success) {
        addMessage("assistant", `Downloaded: ${result.model?.name}`);
      } else {
        addMessage("system", `Failed: ${result.error}`);
      }
    } catch (error) {
      addMessage("system", `Failed: ${errorMessage(error)}`);
    }
    return;
  }

  if (sub === "select") {
    const name = args[1];
    if (!name) {
      addMessage("system", "Usage: <code>/model select &lt;name&gt;</code>");
      return;
    }
    try {
      await send({ kind: "model.select", name });
      const refreshed = await refreshModelStatus();
      const active = refreshed.active;
      const dev = deviceLabel(active?.device);
      addMessage(
        "assistant",
        `Switched to <b>${escapeHtml(active?.label || active?.id || name)}</b>${dev ? ` on ${escapeHtml(dev)}` : ""}.`,
      );
    } catch (error) {
      addMessage("system", `Failed: ${errorMessage(error)}`);
    }
    return;
  }

  if (sub === "remove") {
    const name = args[1];
    if (!name) {
      addMessage("system", "Usage: <code>/model remove &lt;name&gt;</code>");
      return;
    }
    const result = await send({ kind: "model.remove", name });
    addMessage("assistant", result.ok ? `Removed: ${name}` : `Failed: ${result.error}`);
    return;
  }

  addMessage("system", `Unknown model command: ${sub}. Try <code>/model list</code>, <code>/model runtimes</code>, <code>/model download</code>, <code>/model select</code>, <code>/model remove</code>. Use <code>/connect</code> to chat.`);
}

async function cmdDoc(args: string[]): Promise<void> {
  const sub = args[0]?.toLowerCase();
  
  if (!sub || sub === "folders" || sub === "list") {
    const result = await send({ kind: "doc.folders" });
    const folders = result.folders as Array<{path: string; label: string; granted: boolean}>;
    if (!folders.length) {
      addMessage("assistant", "No document folders configured. Add to profile.md under <code>documents:</code>.");
      return;
    }
    let html = "<b>Document folders:</b><ul>";
    for (const f of folders) {
      html += `<li>${f.label}: <code>${f.path}</code> ${f.granted ? "✅" : "⏳"}</li>`;
    }
    html += "</ul>";
    addMessage("assistant", html);
    return;
  }

  if (sub === "read") {
    const path = args[1];
    if (!path) {
      addMessage("system", "Usage: <code>/doc read &lt;path&gt;</code>");
      return;
    }
    addMessage("system", `Reading ${path}...`);
    try {
      const result = await send({ kind: "document.read", path });
      const content = result.content;
      const truncated = result.truncated ? " … <i>(truncated)</i>" : "";
      addMessage("assistant", `<pre>${escapeHtml(content)}${truncated}</pre>`);
    } catch (error) {
      addMessage("system", `Failed: ${errorMessage(error)}`);
    }
    return;
  }

  addMessage("system", `Unknown doc command: ${sub}. Try <code>/doc folders</code>, <code>/doc read &lt;path&gt;</code>.`);
}

async function cmdAttachments(args: string[]): Promise<void> {
  const result = await send({ kind: "attachments.list" });
  const files = result.files as Array<{path: string; name: string; size_bytes: number}>;
  if (!files.length) {
    addMessage("assistant", "No files in attachments directory. Put files in <code>profile/attachments/</code> to upload.");
    return;
  }
  let html = "<b>Attachments:</b><ul>";
  for (const f of files) {
    html += `<li>${f.name} (${(f.size_bytes/1024).toFixed(1)} KB)</li>`;
  }
  html += "</ul>";
  addMessage("assistant", html);
}

async function cmdProfile(args: string[]): Promise<void> {
  const sub = args[0]?.toLowerCase();
  
  if (!sub || sub === "show") {
    await loadProfile();
    return;
  }
  
  if (sub === "keys") {
    const result = await send({ kind: "profile" });
    const profile = result.profile;
    let html = "<b>Profile keys:</b><ul>";
    for (const key of Object.keys(profile.facts || {}).sort()) {
      html += `<li><code>${key}</code></li>`;
    }
    html += "</ul>";
    addMessage("assistant", html);
    return;
  }

  if (sub === "check") {
    const result = await send({ kind: "profile" });
    const profile = result.profile;
    if (profile.warnings.length) {
      let html = "<b>Warnings:</b><ul>";
      for (const w of profile.warnings) html += `<li>${w}</li>`;
      html += "</ul>";
      addMessage("system", html);
    } else {
      addMessage("assistant", "Profile is valid ✓");
    }
    return;
  }

  addMessage("system", `Unknown profile command: ${sub}. Try <code>/profile show</code>, <code>/profile keys</code>, <code>/profile check</code>.`);
}

async function cmdRuntime(args: string[]): Promise<void> {
  const sub = args[0]?.toLowerCase();
  
  if (!sub || sub === "status") {
    const result = await send({ kind: "runtime.list" });
    const runtimes = result.runtimes;
    if (!runtimes.length) {
      addMessage("assistant", "No runtimes detected.");
      return;
    }
    let html = "<b>Runtimes:</b><ul>";
    for (const r of runtimes) {
      const warn = r.requires_warning ? " ⚠️" : "";
      html += `<li>${r.name} (${r.kind}) at ${r.base_url} — ${r.models.length} models${warn}</li>`;
    }
    html += "</ul>";
    addMessage("assistant", html);
    return;
  }

  if (sub === "start") {
    addMessage("system", "Start the runtime manually (e.g., <code>ollama serve</code>).");
    return;
  }

  addMessage("system", `Unknown runtime command: ${sub}. Try <code>/runtime status</code>.`);
}

async function cmdSettings(args: string[]): Promise<void> {
  const sub = args[0]?.toLowerCase();
  
  if (!sub || sub === "show") {
    const result = await send({ kind: "settings.get" });
    const s = result.settings;
    addMessage("assistant", `Token: ${s.token ? "••••••••" : "not set"}<br>Port: ${s.port}`);
    return;
  }

  if (sub === "token") {
    const token = args[1];
    if (!token) {
      addMessage("system", "Usage: <code>/settings token &lt;token&gt;</code>");
      return;
    }
    await send({ kind: "settings.set", token, port: 8765 });
    addMessage("assistant", "Token saved. Reconnecting...");
    await send({ kind: "connect" });
    setStatus("ready");
    await loadProfile();
    try {
      await refreshModelStatus();
    } catch {}
    return;
  }

  if (sub === "port") {
    const port = Number(args[1]);
    if (!port) {
      addMessage("system", "Usage: <code>/settings port &lt;port&gt;</code>");
      return;
    }
    const current = await send({ kind: "settings.get" });
    await send({ kind: "settings.set", token: current.settings?.token || "", port });
    addMessage("assistant", `Port set to ${port}.`);
    return;
  }

  addMessage("system", `Unknown settings command: ${sub}.`);
}

// ===== Page context & chat =====

async function buildChatContext(): Promise<string> {
  try {
    const collected = await send({ kind: "collect" });
    const snapshot = collected.snapshot;
    const parts: string[] = [];
    if (snapshot?.title || snapshot?.url) {
      parts.push(`Page title: ${snapshot.title || "(untitled)"}\nPage URL: ${snapshot.url || ""}`);
    }
    if (snapshot?.content) {
      parts.push(`Visible page content (excerpt):\n${snapshot.content}`);
    }
    const fields = (snapshot?.fields || []).filter((f: any) => !f.disabled && !f.read_only);
    if (fields.length) {
      const fieldSummary = fields
        .map((f: any) => `${f.label || f.name || f.id} (${f.kind})`)
        .join(", ");
      parts.push(`Form fields: ${fieldSummary}`);
    }
    return parts.length ? parts.join("\n\n") : "The current page has no readable text or form fields.";
  } catch (error) {
    return `Could not read the current page: ${errorMessage(error)}`;
  }
}

async function handleChat(text: string): Promise<void> {
  if (text.trim() === "/disconnect") {
    await cmdDisconnect([]);
    return;
  }

  if (!modelConnected) {
    addMessage("system", "Model disconnected. Use <code>/connect</code> to reconnect.");
    return;
  }

  try {
    const pageContext = await buildChatContext();
    const reply = await sendModelChat(text, pageContext);
    addMessage("assistant", escapeHtml(reply).replace(/\n/g, "<br>"));
  } catch (error) {
    addMessage("system", `Chat failed: ${errorMessage(error)}`);
  }
}

async function sendModelChat(text: string, pageContext: string): Promise<string> {
  const result = await send({
    kind: "chat.message",
    text,
    page_context: pageContext,
  });
  return String(result.reply ?? "");
}

// ===== Model status / switcher =====

type ModelEntry = {
  id: string;
  label: string;
  short_label?: string;
  runtime_kind: string;
  runtime_name?: string | null;
  device?: string | null;
  size_bytes?: number | null;
  managed?: boolean;
  installed?: boolean;
  active?: boolean;
};

function deviceLabel(device?: string | null): string {
  const value = String(device || "").toLowerCase();
  if (!value) return "";
  if (value.includes("cloud")) return "Cloud";
  if (["vram", "cuda", "gpu", "metal", "rocm", "gfx"].some((token) => value.includes(token))) {
    return "VRAM";
  }
  if (value.includes("cpu")) return "CPU";
  return value.toUpperCase();
}

async function refreshModelStatus(): Promise<{ active: ModelEntry | null; models: ModelEntry[] }> {
  try {
    const result = await send({ kind: "model.current" });
    const active = (result.active as ModelEntry | null) || null;
    modelConnected = Boolean(active) && !userDisconnected;
    if (active) {
      modelName.textContent = userDisconnected
        ? "Model disconnected"
        : active.short_label || active.label || active.id;
      modelName.title = userDisconnected
        ? "Model disconnected"
        : `${active.label || active.id}${active.runtime_name ? ` — ${active.runtime_name}` : ""}`;
      const dev = deviceLabel(active.device);
      modelDevice.textContent = dev;
      modelDevice.hidden = !dev;
      modelDevice.dataset.kind = dev.toLowerCase();
      modelDot.textContent = modelConnected ? "●" : "○";
      modelDot.dataset.connected = modelConnected ? "true" : "false";
      if (modelConnected) chatInput.placeholder = "Type /help for commands...";
    } else {
      modelName.textContent = "No model connected";
      modelName.title = "No local model available";
      modelDevice.hidden = true;
      modelDot.textContent = "○";
      modelDot.dataset.connected = "false";
    }
    return { active, models: (result.models as ModelEntry[]) || [] };
  } catch (error) {
    modelConnected = false;
    modelName.textContent = "No model connected";
    modelName.title = "Model status unavailable";
    modelDevice.hidden = true;
    modelDot.textContent = "○";
    modelDot.dataset.connected = "false";
    throw error;
  }
}

async function openModelPicker(): Promise<void> {
  modelOverlay.classList.remove("hidden");
  modelList.replaceChildren(make("div", "muted", "Loading models..."));
  try {
    const result = await refreshModelStatus();
    modelList.replaceChildren();
    if (!result.models.length) {
      modelList.append(
        make(
          "div",
          "muted",
          "No models found. Download one with /model download <key> or start Ollama with a model.",
        ),
      );
      return;
    }
    for (const entry of result.models) {
      const row = make("button", "model-row") as HTMLButtonElement;
      row.type = "button";
      if (entry.active) row.classList.add("active");
      const main = make("span", "model-row-main");
      main.append(
        make("span", "model-row-label", entry.short_label || entry.label || entry.id),
      );
      const meta = [
        entry.runtime_name || entry.runtime_kind,
        deviceLabel(entry.device),
        entry.installed === false ? "not installed" : "",
      ]
        .filter(Boolean)
        .join(" · ");
      main.append(make("span", "model-row-meta", meta || entry.id));
      row.append(main);
      if (entry.active) row.append(make("span", "badge low", "active"));
      row.addEventListener("click", () => {
        void switchModel(entry);
      });
      modelList.append(row);
    }
  } catch (error) {
    modelList.replaceChildren(
      make("div", "muted", `Could not load models: ${errorMessage(error)}`),
    );
  }
}

async function switchModel(entry: ModelEntry): Promise<void> {
  modelList.replaceChildren(
    make("div", "muted", `Switching to ${entry.label || entry.id}...`),
  );
  try {
    await send({ kind: "model.select", name: entry.id });
    const result = await refreshModelStatus();
    const active = result.active;
    modelOverlay.classList.add("hidden");
    const label = active?.short_label || active?.label || entry.label || entry.id;
    const dev = deviceLabel(active?.device || entry.device);
    addMessage(
      "assistant",
      `Switched model to <b>${escapeHtml(label)}</b>${dev ? ` on ${escapeHtml(dev)}` : ""}.`,
    );
  } catch (error) {
    modelList.replaceChildren(
      make("div", "muted", `Switch failed: ${errorMessage(error)}`),
    );
  }
}

// ===== Disconnect/Connect Commands =====

async function cmdDisconnect(args: string[]): Promise<void> {
  if (!modelConnected) {
    addMessage("system", "Already disconnected.");
    return;
  }
  disconnectOverlay.classList.remove("hidden");
}

async function cmdConnect(args: string[]): Promise<void> {
  if (modelConnected) {
    addMessage("system", "Already connected to model.");
    return;
  }

  addMessage("system", "Connecting to model...");
  try {
    userDisconnected = false;
    const result = await refreshModelStatus();
    if (!result.active) throw new Error("No local runtime or model found.");
    const label = result.active.short_label || result.active.label || result.active.id;
    const dev = deviceLabel(result.active.device);
    addMessage(
      "assistant",
      `Connected to <b>${escapeHtml(label)}</b>${dev ? ` on ${escapeHtml(dev)}` : ""}.`,
    );
  } catch (error) {
    addMessage("system", `Connection failed: ${errorMessage(error)}`);
  }
}

async function confirmDisconnect(): Promise<void> {
  disconnectOverlay.classList.add("hidden");
  userDisconnected = true;
  modelConnected = false;
  modelName.textContent = "Model disconnected";
  modelName.title = "Model disconnected";
  modelDevice.hidden = true;
  modelDot.textContent = "○";
  modelDot.dataset.connected = "false";
  chatInput.placeholder = "Type /connect to reconnect or /help for commands...";
  addMessage("system", "Disconnected from model. Form filling and chat disabled.");
}

function cancelDisconnect(): void {
  disconnectOverlay.classList.add("hidden");
}

// ===== Confirm/Cancel Disconnect =====

confirmDisconnectBtn.addEventListener("click", () => {
  void confirmDisconnect();
});

cancelDisconnectBtn.addEventListener("click", () => {
  cancelDisconnect();
});

// ===== Plan rendering (same as before) =====

function displayValue(proposal: Proposal): string {
  if (proposal.option_label) return proposal.option_label;
  return proposal.value;
}

function fieldLabel(plan: Plan, fieldId: string): string {
  return plan.proposals.find((item) => item.field_id === fieldId)?.label || fieldId;
}

function renderPlan(plan: Plan): void {
  const card = make("div", "msg assistant plan");
  const count = plan.proposals.length;
  card.append(make("div", "plan-title", `Review ${count} value${count === 1 ? "" : "s"}`));
  card.append(make("div", "plan-url", plan.title || plan.url || "This page"));

  const totalRequired = Number(plan.required_fields || 0);
  const filledRequired = Number(plan.filled_required || 0);
  const pct = totalRequired
    ? Math.max(0, Math.min(100, Math.round((filledRequired / totalRequired) * 100)))
    : 100;
  const progress = make("div", "plan-progress");
  const progressLabel = make(
    "div",
    "plan-progress-label",
    totalRequired
      ? `Required fields: ${filledRequired}/${totalRequired} (${pct}%)`
      : "No required fields on this page",
  );
  const bar = make("div", "progress-bar");
  const fill = make("div", "progress-fill");
  fill.style.width = `${pct}%`;
  bar.append(fill);
  progress.append(progressLabel, bar);
  if (Number(plan.skipped_optional || 0) > 0) {
    progress.append(
      make(
        "div",
        "plan-progress-note",
        `Skipped ${plan.skipped_optional} optional field${plan.skipped_optional === 1 ? "" : "s"} with no profile value`,
      ),
    );
  }
  if (totalRequired > 0 && filledRequired < totalRequired) {
    const missing = totalRequired - filledRequired;
    progress.append(
      make(
        "div",
        "plan-warning",
        `⚠ ${missing} required field${missing === 1 ? "" : "s"} need your input`,
      ),
    );
  }
  card.append(progress);

  const selected = new Set<string>();
  const apply = make("button", "primary", "Apply selected");
  const status = make("div", "plan-status");

  const updateApply = (): void => {
    apply.disabled = selected.size === 0;
    apply.textContent = `Apply ${selected.size}`;
  };

  if (count > 0) {
    const list = make("div", "plan-list");
    for (const proposal of plan.proposals) {
      const row = make("label", "field");
      if (proposal.requires_confirmation) row.classList.add("needs-confirm");

      const checkbox = make("input", "field-check");
      checkbox.type = "checkbox";
      checkbox.checked = !proposal.requires_confirmation;
      if (checkbox.checked) selected.add(proposal.field_id);

      const main = make("span", "field-main");
      main.append(make("span", "field-label", proposal.label));
      main.append(make("span", "field-value", displayValue(proposal)));
      main.append(
        make(
          "span",
          "field-meta",
          `${shortKey(proposal.key)} · ${Math.round(proposal.confidence * 100)}%`,
        ),
      );
      if (proposal.notes && /date format/i.test(proposal.notes)) {
        main.append(make("span", "field-note", proposal.notes));
      }

      const badges = make("span", "badges");
      if (proposal.sensitivity !== "low") {
        badges.append(make("span", `badge ${proposal.sensitivity}`, proposal.sensitivity));
      }
      if (proposal.requires_confirmation) {
        badges.append(make("span", "badge confirm", "confirm"));
      }

      row.append(checkbox, main, badges);
      row.title = proposal.notes || proposal.source;
      list.append(row);

      checkbox.addEventListener("change", () => {
        if (checkbox.checked) selected.add(proposal.field_id);
        else selected.delete(proposal.field_id);
        updateApply();
      });
    }
    card.append(list);
  }

  if (plan.unresolved.length > 0) {
    const details = make("details", "unresolved");
    details.append(
      make("summary", undefined, `Needs your input (${plan.unresolved.length})`),
    );
    for (const item of plan.unresolved) {
      const row = make("div", "unresolved-row");
      const heading = make("span", "unresolved-label", item.label || item.field_id);
      if (item.required) heading.append(make("span", "badge confirm", "required"));
      row.append(heading);
      row.append(make("span", "unresolved-reason", item.reason));
      if (item.askable && item.key) {
        const answer = make("button", "link answer-btn", "Answer in chat") as HTMLButtonElement;
        answer.type = "button";
        answer.addEventListener("click", () => startQuestions([item]));
        row.append(answer);
      }
      details.append(row);
    }
    card.append(details);
  }

  const footer = make("div", "plan-actions");
  footer.append(apply, status);
  card.append(footer);
  messages.append(card);
  updateApply();
  scrollDown();

  apply.addEventListener("click", () => {
    void applyPlan(plan, apply, status, selected);
  });
}

async function applyPlan(
  plan: Plan,
  apply: HTMLButtonElement,
  status: HTMLDivElement,
  selected: Set<string>,
): Promise<void> {
  if (!modelConnected) {
    status.textContent = "Model disconnected. Use /connect first.";
    return;
  }
  const chosen = plan.proposals.filter((item) => selected.has(item.field_id));
  if (chosen.length === 0) return;

  const actions = chosen.map((item) => ({
    field_id: item.field_id,
    kind: item.action,
    value: item.value,
    label: item.option_label || undefined,
  }));

  apply.disabled = true;
  apply.textContent = "Filling...";
  status.textContent = "";

  try {
    const result = await send({
      kind: "apply",
      sessionId: plan.session_id,
      actions,
    });
    const results = result.results as Array<{
      field_id: string;
      ok: boolean;
      value: string;
      error?: string;
    }>;
    const succeeded = results.filter((item) => item.ok).length;
    const failed = results.filter((item) => !item.ok);

    status.textContent = `${succeeded} filled${failed.length ? ` · ${failed.length} unverified` : ""}`;
    addMessage(
      "assistant",
      `Done. I filled ${succeeded} field${succeeded === 1 ? "" : "s"}${
        failed.length ? `, but ${failed.length} could not be verified` : ""
      }.`,
    );
    if (failed.length > 0) {
      addMessage(
        "system",
        `Please check: ${failed.map((item) => fieldLabel(plan, item.field_id)).join(", ")}.`,
      );
    }

    addMessage("system", "Taking a screenshot for your review...");
    await sleep(250);
    try {
      const shot = await send({ kind: "screenshot", sessionId: plan.session_id });
      addMessage("system", `Screenshot saved: ${shot.screenshot.path}`);
    } catch (error) {
      addMessage("system", `I could not take the screenshot: ${errorMessage(error)}`);
    }

    addMessage("assistant", "Now check the page and submit it yourself. I never submit forms.");
    apply.textContent = "Applied";
  } catch (error) {
    status.textContent = errorMessage(error);
    apply.disabled = false;
    apply.textContent = "Try again";
  }
}

// ===== Settings =====

async function saveSettings(): Promise<void> {
  const token = tokenInput.value.trim();
  const current = await send({ kind: "settings.get" });
  const port = Number(current.settings?.port) || 8765;
  settingsStatus.textContent = "";
  if (!token) {
    settingsStatus.textContent = "Paste the token printed by 'micro-pen serve'.";
    return;
  }
  try {
    await send({ kind: "settings.set", token, port });
    settingsStatus.textContent = "Saved. Connecting...";
    await send({ kind: "connect" });
    setStatus("ready");
    settingsStatus.textContent = "Connected.";
    addMessage("system", "Connected to the local daemon.");
    await loadProfile();
    try {
      const model = await refreshModelStatus();
      if (model.active) {
        const label = model.active.short_label || model.active.label || model.active.id;
        const dev = deviceLabel(model.active.device);
        addMessage(
          "assistant",
          `Model ready: <b>${escapeHtml(label)}</b>${dev ? ` on ${escapeHtml(dev)}` : ""}.`,
        );
      }
    } catch {}
    closeSettings();
  } catch (error) {
    setStatus("offline");
    settingsStatus.textContent = errorMessage(error);
  }
}

// ===== Init =====

byId("settings-btn").addEventListener("click", openSettings);
byId("close-settings").addEventListener("click", closeSettings);
byId("save-settings").addEventListener("click", () => {
  void saveSettings();
});
byId("model-btn").addEventListener("click", () => {
  void openModelPicker();
});
closeModelsBtn.addEventListener("click", () => {
  modelOverlay.classList.add("hidden");
});

byId<HTMLFormElement>("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  const text = chatInput.value.trim();
  if (!text) return;
  chatInput.value = "";
  addMessage("user", escapeHtml(text));
  void executeCommand(text);
});

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

// Register commands
registerCommand({
  name: "help",
  aliases: ["h", "?"],
  description: "Show available commands",
  usage: "",
  handler: cmdHelp,
});

registerCommand({
  name: "init",
  aliases: ["i"],
  description: "Create a new profile",
  usage: " [--demo] [--force]",
  handler: cmdInit,
});

registerCommand({
  name: "fill",
  aliases: ["f"],
  description: "Fill the current page's form",
  usage: " [--attachments]",
  handler: cmdFill,
});

registerCommand({
  name: "model",
  aliases: ["m"],
  description: "Manage models and runtimes",
  usage: " list|runtimes|download|select|remove",
  handler: cmdModel,
});

registerCommand({
  name: "connect",
  aliases: ["c"],
  description: "Connect to local model",
  usage: "",
  handler: cmdConnect,
});

registerCommand({
  name: "disconnect",
  aliases: ["dc"],
  description: "Disconnect from model (disables form filling & chat)",
  usage: "",
  handler: cmdDisconnect,
});

registerCommand({
  name: "doc",
  aliases: ["d", "docs"],
  description: "Manage document folders and read files",
  usage: " folders|read <path>",
  handler: cmdDoc,
});

registerCommand({
  name: "attachments",
  aliases: ["att", "a"],
  description: "List files in attachments directory",
  usage: "",
  handler: cmdAttachments,
});

registerCommand({
  name: "profile",
  aliases: ["p"],
  description: "Inspect profile",
  usage: " show|keys|check",
  handler: cmdProfile,
});

registerCommand({
  name: "runtime",
  aliases: ["r", "rt"],
  description: "Check runtime status",
  usage: " status|start",
  handler: cmdRuntime,
});

registerCommand({
  name: "settings",
  aliases: ["s", "config"],
  description: "Manage daemon connection settings",
  usage: " show|token <token>|port <port>",
  handler: cmdSettings,
});

async function init(): Promise<void> {
  addMessage(
    "assistant",
    "Hi. I'm micro pen, your local form-filling agent.<br>" +
    "Type <code>/help</code> for commands.<br>" +
    "• <code>/fill</code> — fill current page<br>" +
    "• <code>/connect</code> / <code>/disconnect</code> — model on/off<br>" +
    "• <code>/model list</code> — manage models<br>" +
    "• <code>/doc read &lt;path&gt;</code> — read documents<br>" +
    "• <code>/attachments</code> — list uploadable files<br>" +
    "• Just type to chat with local LLM (when connected)"
  );

  try {
    const result = await send({ kind: "settings.get" });
    const settings = result.settings as Settings;
    tokenInput.value = settings.token;

    if (!settings.token) {
      addMessage(
        "system",
        "First, start the daemon with <code>micro-pen serve</code> and paste the pairing token in Settings."
      );
      openSettings();
      return;
    }

    await send({ kind: "connect" });
    setStatus("ready");
    await loadProfile();
    
    // Show the active model if one is available
    try {
      const model = await refreshModelStatus();
      if (model.active) {
        const label = model.active.short_label || model.active.label || model.active.id;
        const dev = deviceLabel(model.active.device);
        addMessage("assistant", `Model ready: <b>${escapeHtml(label)}</b>${dev ? ` on ${escapeHtml(dev)}` : ""}.`);
      } else {
        addMessage("system", "No local model available. Use <code>/model download</code> then <code>/connect</code>.");
      }
    } catch {
      addMessage("system", "Could not read model status. Is the daemon running?");
    }
  } catch (error) {
    setStatus("offline");
    addMessage(
      "system",
      `Not connected yet: ${errorMessage(error)}. Open Settings to fix it.`
    );
  }
}

void init();