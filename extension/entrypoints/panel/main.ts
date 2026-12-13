import "./style.css";
import { browser } from "wxt/browser";

import type {
  FillPlan as Plan,
  Proposal,
  Sensitivity,
} from "../../lib/protocol";

type Role = "user" | "assistant" | "system";

type Settings = { token: string; port: number };

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) throw new Error("Missing #app");

app.innerHTML = `
  <div class="app">
    <header class="top">
      <div class="brand"><span class="logo">mp</span><span>micro pen</span></div>
      <div class="top-right">
        <span id="status" class="status" data-status="idle" title="Not connected">●</span>
        <button id="settings-btn" class="icon" title="Settings">Settings</button>
      </div>
    </header>
    <main id="messages" class="messages"></main>
    <div class="quickbar">
      <button id="fill-btn" class="primary">Fill this page</button>
    </div>
    <form id="composer" class="composer">
      <input id="chat-input" autocomplete="off" placeholder="Ask micro pen..." />
      <button type="submit" class="send">Send</button>
    </form>
  </div>
  <div id="settings" class="overlay hidden">
    <div class="sheet">
      <h2>Connect to the daemon</h2>
      <p class="muted">Start the local daemon in a terminal:<br /><code>micro-pen serve</code><br />Then paste the pairing token it prints.</p>
      <label>Pairing token <input id="token" type="password" autocomplete="off" spellcheck="false" /></label>
      <label>Port <input id="port" type="number" min="1024" max="65535" /></label>
      <div id="settings-status" class="muted"></div>
      <div class="row">
        <button id="save-settings" class="primary" type="button">Save and connect</button>
        <button id="close-settings" class="ghost" type="button">Close</button>
      </div>
      <hr />
      <div id="profile-info" class="muted"></div>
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
const portInput = byId<HTMLInputElement>("port");
const settingsOverlay = byId<HTMLDivElement>("settings");
const settingsStatus = byId<HTMLDivElement>("settings-status");
const profileInfo = byId<HTMLDivElement>("profile-info");
const chatInput = byId<HTMLInputElement>("chat-input");
const fillButton = byId<HTMLButtonElement>("fill-btn");

function scrollDown(): void {
  requestAnimationFrame(() => {
    messages.scrollTop = messages.scrollHeight;
  });
}

function addMessage(role: Role, text: string): HTMLDivElement {
  const node = make("div", `msg ${role}`);
  const body = make("div", "body", text);
  node.append(body);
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
  tokenInput.focus();
}

function closeSettings(): void {
  settingsOverlay.classList.add("hidden");
}

function shortKey(key: string): string {
  return key.split(".").slice(-2).join(".");
}

function displayValue(proposal: Proposal): string {
  if (proposal.option_label) return proposal.option_label;
  return proposal.value;
}

function fieldLabel(plan: Plan, fieldId: string): string {
  return plan.proposals.find((item) => item.field_id === fieldId)?.label || fieldId;
}

async function loadProfile(): Promise<void> {
  try {
    const result = await send({ kind: "profile" });
    const profile = result.profile;
    profileInfo.textContent = `${profile.name || "No name yet"}\n${profile.facts} facts\n${profile.path}`;
  } catch (error) {
    profileInfo.textContent = errorMessage(error);
  }
}

function renderPlan(plan: Plan): void {
  const card = make("div", "msg assistant plan");
  const count = plan.proposals.length;
  card.append(make("div", "plan-title", `Review ${count} value${count === 1 ? "" : "s"}`));
  card.append(make("div", "plan-url", plan.title || plan.url || "This page"));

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
      row.append(make("span", "unresolved-label", item.label || item.field_id));
      row.append(make("span", "unresolved-reason", item.reason));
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

async function fillPage(): Promise<void> {
  fillButton.disabled = true;
  const original = fillButton.textContent;
  fillButton.textContent = "Reading...";

  try {
    const collected = await send({ kind: "collect" });
    const snapshot = collected.snapshot;
    const fields = snapshot?.fields?.length ?? 0;
    if (fields === 0) {
      addMessage("assistant", "I did not find any form fields on this page.");
      return;
    }

    addMessage("system", `Found ${fields} fields on ${snapshot.title || snapshot.url}.`);
    addMessage("assistant", "Preparing values from your profile...");

    const planned = await send({ kind: "plan", snapshot });
    const plan = planned.plan as Plan;
    if (plan.proposals.length === 0 && plan.unresolved.length === 0) {
      addMessage("assistant", "There was nothing I could prepare for this page.");
      return;
    }
    renderPlan(plan);
  } catch (error) {
    addMessage("system", `Could not read this page: ${errorMessage(error)}`);
    if (String(errorMessage(error)).toLowerCase().includes("token")) openSettings();
  } finally {
    fillButton.disabled = false;
    fillButton.textContent = original || "Fill this page";
  }
}

async function saveSettings(): Promise<void> {
  const token = tokenInput.value.trim();
  const port = Number(portInput.value) || 8765;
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
    closeSettings();
  } catch (error) {
    setStatus("offline");
    settingsStatus.textContent = errorMessage(error);
  }
}

byId("settings-btn").addEventListener("click", openSettings);
byId("close-settings").addEventListener("click", closeSettings);
byId("save-settings").addEventListener("click", () => {
  void saveSettings();
});
fillButton.addEventListener("click", () => {
  void fillPage();
});

byId<HTMLFormElement>("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  const text = chatInput.value.trim();
  if (!text) return;
  chatInput.value = "";
  addMessage("user", text);
  send({ kind: "chat", text })
    .then((result) => addMessage("assistant", result.reply))
    .catch((error) => addMessage("system", errorMessage(error)));
});

async function init(): Promise<void> {
  addMessage(
    "assistant",
    "Hi. I run entirely on this computer.\nOpen a form in this tab, then click Fill this page. I will show every value before I touch the page, and I never submit forms.",
  );

  try {
    const result = await send({ kind: "settings.get" });
    const settings = result.settings as Settings;
    tokenInput.value = settings.token;
    portInput.value = String(settings.port);

    if (!settings.token) {
      addMessage(
        "system",
        "First, start the daemon with 'micro-pen serve' and paste the pairing token in Settings.",
      );
      openSettings();
      return;
    }

    await send({ kind: "connect" });
    setStatus("ready");
    await loadProfile();
  } catch (error) {
    setStatus("offline");
    addMessage(
      "system",
      `Not connected yet: ${errorMessage(error)}. Open Settings to fix it.`,
    );
  }
}

void init();
