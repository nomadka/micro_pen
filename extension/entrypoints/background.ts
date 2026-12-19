import { browser } from "wxt/browser";
import { defineBackground } from "wxt/utils/define-background";

type Settings = { token: string; port: number };
type ConnectionStatus = "idle" | "connecting" | "ready" | "offline" | "unauthorized";

const NAMESPACE = "micropen";
const CONTENT_FILE = "reader.js";
const DEFAULT_SETTINGS: Settings = { token: "", port: 8765 };

class DaemonClient {
  private settings: Settings;
  private socket: WebSocket | null = null;
  private connecting: Promise<void> | null = null;
  private pending = new Map<
    string,
    { resolve: (value: any) => void; reject: (error: Error) => void; timer: number }
  >();
  status: ConnectionStatus = "idle";
  lastError = "";

  constructor(settings: Settings) {
    this.settings = settings;
  }

  setSettings(settings: Settings): void {
    this.settings = settings;
    this.close();
    this.status = "idle";
    this.lastError = "";
  }

  close(): void {
    this.socket?.close();
    this.socket = null;
  }

  private connect(): Promise<void> {
    if (this.status === "ready" && this.socket?.readyState === WebSocket.OPEN) {
      return Promise.resolve();
    }
    if (this.connecting) return this.connecting;

    this.connecting = new Promise<void>((resolve, reject) => {
      if (!this.settings.token) {
        this.status = "unauthorized";
        this.lastError = "No pairing token. Open Settings and paste it.";
        reject(new Error(this.lastError));
        return;
      }

      const socket = new WebSocket(`ws://127.0.0.1:${this.settings.port}/ws`);
      let settled = false;
      const timer = setTimeout(() => {
        if (settled) return;
        settled = true;
        this.status = "offline";
        this.lastError = "The daemon did not answer. Is 'micro-pen serve' running?";
        socket.close();
        reject(new Error(this.lastError));
      }, 8000) as unknown as number;

      socket.onopen = () => {
        this.status = "connecting";
        socket.send(JSON.stringify({ type: "auth", token: this.settings.token }));
      };

      socket.onmessage = (event) => {
        let message: any;
        try {
          message = JSON.parse(String(event.data));
        } catch {
          return;
        }

        if (message.type === "hello") {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          this.status = "ready";
          this.lastError = "";
          this.socket = socket;
          resolve();
          return;
        }

        if (message.type === "error" && !message.id) {
          if (settled) return;
          settled = true;
          clearTimeout(timer);
          this.status = message.error === "unauthorized" ? "unauthorized" : "offline";
          this.lastError =
            message.error === "unauthorized"
              ? "Pairing token rejected. Check Settings."
              : String(message.error || "Connection failed.");
          socket.close();
          reject(new Error(this.lastError));
          return;
        }

        this.dispatch(message);
      };

      socket.onclose = () => {
        if (this.socket === socket) {
          this.socket = null;
          if (this.status !== "unauthorized") this.status = "offline";
        }
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          this.status = "offline";
          reject(new Error("Connection closed before the daemon answered."));
        }
        this.rejectPending("The daemon connection was lost.");
      };
    }).finally(() => {
      this.connecting = null;
    });

    return this.connecting;
  }

  async request(type: string, payload: Record<string, unknown> = {}, timeoutMs = 30000): Promise<any> {
    await this.connect();
    return new Promise((resolve, reject) => {
      const socket = this.socket;
      if (!socket || socket.readyState !== WebSocket.OPEN) {
        reject(new Error("Not connected to the daemon."));
        return;
      }
      const id = crypto.randomUUID();
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error("The daemon did not answer in time."));
      }, timeoutMs) as unknown as number;
      this.pending.set(id, { resolve, reject, timer });
      socket.send(JSON.stringify({ type, id, payload }));
    });
  }

  private dispatch(message: any): void {
    if (!message?.id) return;
    const waiting = this.pending.get(message.id);
    if (!waiting) return;
    this.pending.delete(message.id);
    clearTimeout(waiting.timer);
    if (message.type === "error") {
      waiting.reject(new Error(String(message.error || "Request failed.")));
    } else {
      waiting.resolve(message);
    }
  }

  private rejectPending(reason: string): void {
    for (const [id, waiting] of this.pending) {
      clearTimeout(waiting.timer);
      waiting.reject(new Error(reason));
      this.pending.delete(id);
    }
  }
}

let client: DaemonClient | null = null;

async function loadSettings(): Promise<Settings> {
  const stored = await browser.storage.local.get(DEFAULT_SETTINGS);
  return {
    token: String(stored.token ?? ""),
    port: Number(stored.port) || DEFAULT_SETTINGS.port,
  };
}

async function getClient(): Promise<DaemonClient> {
  if (!client) {
    client = new DaemonClient(await loadSettings());
  }
  return client;
}

async function getActiveTab() {
  const tabs = await browser.tabs.query({ active: true, currentWindow: true });
  const tab = tabs[0];
  if (!tab || typeof tab.id !== "number") {
    throw new Error("No active tab. Click the micro pen icon on the page first.");
  }
  return tab;
}

function assertWebPage(url: string | undefined): void {
  if (!url || !/^https?:\/\//i.test(url)) {
    throw new Error("Open a normal website (http or https) first. Browser pages are off limits.");
  }
}

async function ensureContent(tabId: number): Promise<void> {
  try {
    const response = await browser.tabs.sendMessage(tabId, { namespace: NAMESPACE, kind: "ping" });
    if (response?.ok) return;
  } catch {
    // Not injected yet.
  }
  await browser.scripting.executeScript({
    target: { tabId },
    files: [CONTENT_FILE as any],
  });
  await new Promise((resolve) => setTimeout(resolve, 60));
}

async function sendToTab(tabId: number, message: Record<string, unknown>): Promise<any> {
  await ensureContent(tabId);
  const response = await browser.tabs.sendMessage(tabId, { namespace: NAMESPACE, ...message });
  if (!response?.ok) {
    throw new Error(String(response?.error || "The page did not respond."));
  }
  return response;
}

async function handle(message: Record<string, any>): Promise<Record<string, any>> {
  switch (message.kind) {
    case "settings.get":
      return { ok: true, settings: await loadSettings() };

    case "settings.set": {
      const settings: Settings = {
        token: String(message.token ?? "").trim(),
        port: Number(message.port) || DEFAULT_SETTINGS.port,
      };
      await browser.storage.local.set(settings);
      if (client) client.setSettings(settings);
      else client = new DaemonClient(settings);
      return { ok: true, settings };
    }

    case "connect": {
      const daemon = await getClient();
      await daemon.request("ping", {}, 8000);
      return { ok: true, status: daemon.status };
    }

    case "connection.status": {
      const daemon = await getClient();
      return { ok: true, status: daemon.status, error: daemon.lastError };
    }

    case "profile": {
      const daemon = await getClient();
      const response = await daemon.request("profile.summary");
      return { ok: true, profile: response.profile };
    }

    case "chat": {
      const daemon = await getClient();
      const response = await daemon.request("chat", { text: String(message.text ?? "") });
      return { ok: true, reply: response.reply };
    }

    case "collect": {
      const tab = await getActiveTab();
      assertWebPage(tab.url);
      const response = await sendToTab(tab.id as number, { kind: "collect" });
      return { ok: true, snapshot: response.snapshot };
    }

    case "plan": {
      const daemon = await getClient();
      const response = await daemon.request(
        "plan.request",
        { snapshot: message.snapshot },
        45000,
      );
      return { ok: true, plan: response.plan };
    }

    case "apply": {
      const daemon = await getClient();
      const tab = await getActiveTab();
      assertWebPage(tab.url);
      const response = await sendToTab(tab.id as number, {
        kind: "apply",
        actions: message.actions ?? [],
      });
      if (message.sessionId) {
        await daemon.request("actions.verified", {
          session_id: message.sessionId,
          results: response.results,
        });
      }
      return { ok: true, results: response.results };
    }

    case "screenshot": {
      const daemon = await getClient();
      const tab = await getActiveTab();
      assertWebPage(tab.url);
      if (typeof tab.windowId !== "number") throw new Error("No browser window for this tab.");
      const dataUrl = await browser.tabs.captureVisibleTab(tab.windowId, { format: "png" });
      const response = await daemon.request(
        "screenshot",
        { session_id: message.sessionId, data_url: dataUrl },
        60000,
      );
      return { ok: true, screenshot: response };
    }

    // --- Stage 2: Model runtime handlers ---

    case "model.runtimes": {
      const daemon = await getClient();
      const response = await daemon.request("runtime.list", {
        include_cloud: message.includeCloud ?? false,
        cloud_url: message.cloudUrl ?? null,
      });
      return { ok: true, runtimes: response.runtimes, current: response.current };
    }

    case "runtime.list": {
      const daemon = await getClient();
      const response = await daemon.request("runtime.list", {
        include_cloud: message.include_cloud ?? false,
        cloud_url: message.cloud_url ?? null,
      });
      return { ok: true, runtimes: response.runtimes, current: response.current };
    }

    case "model.list": {
      const daemon = await getClient();
      const response = await daemon.request("model.list");
      return { ok: true, models: response.models, default: response.default, total_size_bytes: response.total_size_bytes };
    }

    case "model.download": {
      const daemon = await getClient();
      const response = await daemon.request("model.download", { key: message.key }, 600000);
      return { ok: response.success, model: response.model, error: response.error };
    }

    case "model.select": {
      const daemon = await getClient();
      const response = await daemon.request("model.select", { name: message.name });
      return { ok: response.ok, model: response.model, current: response.current };
    }

    case "model.current": {
      const daemon = await getClient();
      const response = await daemon.request("model.current");
      return { ok: true, active: response.active, models: response.models ?? [] };
    }

    case "model.remove": {
      const daemon = await getClient();
      const response = await daemon.request("model.remove", { name: message.name });
      return { ok: response.ok };
    }

    case "model.propose": {
      const daemon = await getClient();
      const response = await daemon.request(
        "model.propose",
        {
          snapshot: message.snapshot,
          unresolved: message.unresolved,
          model_name: message.modelName ?? null,
          force_cpu: message.forceCpu ?? false,
        },
        120000,
      );
      return { ok: true, proposals: response.proposals, model_name: response.model_name, runtime_device: response.runtime_device };
    }

    case "chat.message": {
      const daemon = await getClient();
      const response = await daemon.request(
        "chat.message",
        {
          text: String(message.text ?? ""),
          profile_summary: message.profileSummary ?? null,
          page_context: String(message.page_context ?? ""),
          _messages: message._messages ?? null,
        },
        180000,
      );
      return { ok: true, reply: response.reply };
    }

    // --- Stage 2: Document handlers ---

    case "doc.folders": {
      const daemon = await getClient();
      const response = await daemon.request("document.folders");
      return { ok: true, folders: response.folders };
    }

    case "doc.list": {
      const daemon = await getClient();
      const response = await daemon.request("documents.list");
      return { ok: true, folders: response.folders };
    }

    case "document.read": {
      const daemon = await getClient();
      const response = await daemon.request("document.read", { path: message.path });
      return { ok: true, ...response };
    }

    case "file.upload.propose": {
      const daemon = await getClient();
      const response = await daemon.request("file.upload.propose", { label: message.label });
      return { ok: true, ...response };
    }

    case "attachments.list": {
      const daemon = await getClient();
      const response = await daemon.request("attachments.list", { extensions: message.extensions ?? null });
      return { ok: true, files: response.files };
    }

    // --- Stage 2: Doctor ---

    case "doctor": {
      const daemon = await getClient();
      const response = await daemon.request("doctor");
      return { ok: true, ...response };
    }

    default:
      return { ok: false, error: `Unknown action: ${message.kind}` };
  }
}

function configureSidebar(): void {
  const anyBrowser = browser as any;
  if (anyBrowser.sidePanel?.setPanelBehavior) {
    anyBrowser.sidePanel
      .setPanelBehavior({ openPanelOnActionClick: true })
      .catch((error: unknown) => console.warn("micro pen: side panel setup failed", error));
  }
  if (anyBrowser.sidebarAction?.open) {
    browser.action.onClicked.addListener(() => {
      anyBrowser.sidebarAction
        .open()
        .catch((error: unknown) => console.warn("micro pen: sidebar open failed", error));
    });
  }
}

export default defineBackground(() => {
  configureSidebar();

  browser.runtime.onMessage.addListener((message: any, _sender, sendResponse) => {
    if (message?.namespace !== NAMESPACE) return;
    handle(message)
      .then(sendResponse)
      .catch((error) =>
        sendResponse({
          ok: false,
          error: error instanceof Error ? error.message : String(error),
        }),
      );
    return true;
  });
});
