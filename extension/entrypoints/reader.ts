import { browser } from "wxt/browser";
import { defineUnlistedScript } from "wxt/utils/define-unlisted-script";

import type {
  ApplyAction,
  ApplyResult,
  FieldSnapshot,
  OptionSnapshot,
  PageSnapshot,
} from "../lib/protocol";

const MARKER = "__micropen_content_v1";
const ID_ATTR = "data-micropen-id";
const GROUP_ATTR = "data-micropen-group";
const VALUE_ATTR = "data-micropen-value";
const SKIP_TYPES = new Set([
  "hidden",
  "submit",
  "button",
  "reset",
  "image",
  "range",
  "color",
  "search",
]);

function clean(value: string | null | undefined): string {
  return (value || "")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\s*\*\s*$/, "")
    .replace(/\s*\(required\)\s*$/i, "")
    .slice(0, 200);
}

function textOf(node: Node | null | undefined): string {
  return clean(node?.textContent);
}

function collectRoots(root: Document | ShadowRoot = document): Array<Document | ShadowRoot> {
  const roots: Array<Document | ShadowRoot> = [];
  const visit = (current: Document | ShadowRoot): void => {
    roots.push(current);
    for (const element of Array.from(current.querySelectorAll<HTMLElement>("*"))) {
      if (element.shadowRoot) visit(element.shadowRoot);
    }
  };
  visit(root);
  return roots;
}

function queryAllDeep<T extends Element = HTMLElement>(
  selector: string,
  root: Document | ShadowRoot = document,
): T[] {
  const found: T[] = [];
  for (const current of collectRoots(root)) {
    found.push(...Array.from(current.querySelectorAll<T>(selector)));
  }
  return found;
}

function queryFirstDeep<T extends Element = HTMLElement>(
  selector: string,
  root: Document | ShadowRoot = document,
): T | null {
  for (const current of collectRoots(root)) {
    const found = current.querySelector<T>(selector);
    if (found) return found;
  }
  return null;
}

function resolveId(element: HTMLElement, id: string): HTMLElement | null {
  const root = element.getRootNode();
  if (root instanceof ShadowRoot) {
    const found = root.querySelector<HTMLElement>(`[id="${escapeAttribute(id)}"]`);
    if (found) return found;
  }
  return document.getElementById(id);
}

function isVisible(element: HTMLElement): boolean {
  if (!element.isConnected) return false;
  const style = window.getComputedStyle(element);
  if (style.display === "none" || style.visibility === "hidden") return false;
  const rect = element.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}

function hasVisibleLabel(element: HTMLInputElement): boolean {
  const label = element.labels?.[0] ?? element.closest("label");
  return label ? isVisible(label as HTMLElement) : false;
}

function isUsable(element: HTMLElement): boolean {
  const control = element as HTMLInputElement;
  if (control.disabled) return false;
  if (element instanceof HTMLInputElement && (element.type === "radio" || element.type === "checkbox")) {
    return isVisible(element) || hasVisibleLabel(element);
  }
  return isVisible(element);
}

function escapeAttribute(value: string): string {
  return value.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
}

function labelFor(element: HTMLElement): string {
  const aria = element.getAttribute("aria-label");
  if (aria) return clean(aria);

  const labelledBy = element.getAttribute("aria-labelledby");
  if (labelledBy) {
    const text = labelledBy
      .split(/\s+/)
      .map((id) => resolveId(element, id)?.textContent ?? "")
      .join(" ");
    if (text.trim()) return clean(text);
  }

  if (
    element instanceof HTMLInputElement ||
    element instanceof HTMLSelectElement ||
    element instanceof HTMLTextAreaElement
  ) {
    const labels = element.labels;
    if (labels && labels.length > 0) {
      const text = textOf(labels[0]);
      if (text) return text;
    }
  }

  if (element.id) {
    const root = element.getRootNode();
    const scope: Document | ShadowRoot = root instanceof ShadowRoot ? root : document;
    const label = Array.from(scope.querySelectorAll<HTMLLabelElement>("label[for]")).find(
      (item) => item.htmlFor === element.id,
    );
    if (label) {
      const text = textOf(label);
      if (text) return text;
    }
  }

  const wrapping = element.closest("label");
  if (wrapping) {
    const text = textOf(wrapping);
    if (text) return text;
  }

  const fieldset = element.closest("fieldset");
  const legend = fieldset?.querySelector("legend");
  if (legend) {
    const text = textOf(legend);
    if (text) return text;
  }

  let sibling = element.previousElementSibling;
  for (let depth = 0; depth < 2 && !sibling; depth += 1) {
    const parent = element.parentElement;
    if (!parent) break;
    sibling = parent.previousElementSibling;
  }
  if (sibling) {
    const tag = sibling.tagName;
    if (tag === "LABEL" || tag === "SPAN" || tag === "P" || tag === "DIV") {
      const text = textOf(sibling);
      if (text.length >= 2 && text.length <= 120) return text;
    }
  }

  return clean(element.getAttribute("placeholder") || element.getAttribute("title") || "");
}

function groupLabel(first: HTMLInputElement): string {
  const fieldset = first.closest("fieldset");
  const legend = fieldset?.querySelector("legend");
  if (legend) {
    const text = textOf(legend);
    if (text) return text;
  }

  const group = first.closest<HTMLElement>("[role='radiogroup'], [role='group']");
  if (group) {
    const aria = group.getAttribute("aria-label");
    if (aria) return clean(aria);
    const labelledBy = group.getAttribute("aria-labelledby");
    if (labelledBy) {
      const text = labelledBy
        .split(/\s+/)
        .map((id) => resolveId(group, id)?.textContent ?? "")
        .join(" ");
      if (text.trim()) return clean(text);
    }
  }

  const container = first.closest("fieldset, section, div");
  if (container) {
    const heading = container.querySelector("legend, h1, h2, h3, h4, .label, .form-label");
    if (heading) {
      const text = textOf(heading);
      if (text) return text;
    }
  }

  return clean(first.name || first.id || "choice");
}

function kindOf(element: HTMLElement): string | null {
  if (element instanceof HTMLTextAreaElement) return "textarea";
  if (element instanceof HTMLSelectElement) return "select";
  if (element instanceof HTMLInputElement) {
    const type = (element.type || "text").toLowerCase();
    if (type === "password") return null;
    if (SKIP_TYPES.has(type)) return null;
    if (type === "checkbox") return "checkbox";
    if (type === "radio") return "radio";
    if (type === "file") return "file";
    if (type === "email" || type === "tel" || type === "url" || type === "number" || type === "date") {
      return type;
    }
    return "text";
  }
  if (element.isContentEditable) return "text";
  return null;
}

function collect(): PageSnapshot {
  const elements = queryAllDeep<HTMLElement>(
    "input, select, textarea, [contenteditable]:not([contenteditable='false'])",
  );
  const allRadios = queryAllDeep<HTMLInputElement>("input[type='radio']");
  const formIds = new WeakMap<HTMLFormElement, number>();
  const rootIds = new WeakMap<object, number>();
  let formCounter = 0;
  let rootCounter = 0;
  let counter = 0;
  const fields: FieldSnapshot[] = [];
  const seenRadioGroups = new Set<string>();

  const nextId = (prefix: string): string => {
    counter += 1;
    return `${prefix}-${counter}`;
  };

  const formKey = (form: HTMLFormElement | null): string => {
    if (!form) return "document";
    if (!formIds.has(form)) {
      formCounter += 1;
      formIds.set(form, formCounter);
    }
    return `form${formIds.get(form)}`;
  };

  const rootKey = (element: Element): string => {
    const root = element.getRootNode();
    if (!rootIds.has(root)) {
      rootCounter += 1;
      rootIds.set(root, rootCounter);
    }
    return `root${rootIds.get(root)}`;
  };

  for (const element of elements) {
    if (element.closest("[data-micropen-ignore]")) continue;
    const kind = kindOf(element);
    if (!kind) continue;
    if (!isUsable(element)) continue;

    if (element instanceof HTMLInputElement && element.type === "radio") {
      const elementRoot = element.getRootNode();
      const groupId = `${rootKey(element)}::${formKey(element.form)}::${element.name || element.id || "unnamed"}`;
      if (seenRadioGroups.has(groupId)) continue;
      seenRadioGroups.add(groupId);

      const radios = allRadios.filter(
        (radio) =>
          radio.form === element.form &&
          radio.name === element.name &&
          radio.getRootNode() === elementRoot,
      );
      if (radios.length === 0) continue;

      const fieldId = nextId("radio");
      const options: OptionSnapshot[] = [];
      let checked = "";
      radios.forEach((radio, index) => {
        const synthetic = `${fieldId}-${index}`;
        radio.setAttribute(GROUP_ATTR, fieldId);
        radio.setAttribute(VALUE_ATTR, synthetic);
        options.push({
          value: synthetic,
          label: labelFor(radio) || radio.value || `Option ${index + 1}`,
        });
        if (radio.checked) checked = synthetic;
      });

      fields.push({
        id: fieldId,
        kind: "radio",
        label: groupLabel(element),
        name: element.name || "",
        element_id: element.id || "",
        placeholder: "",
        autocomplete: element.getAttribute("autocomplete") || "",
        required: radios.some((radio) => radio.required),
        disabled: false,
        read_only: false,
        options,
        current_value: checked,
        max_length: null,
        pattern: "",
        section: "",
      });
      continue;
    }

    let fieldId = element.getAttribute(ID_ATTR);
    if (!fieldId) {
      fieldId = nextId("field");
      element.setAttribute(ID_ATTR, fieldId);
    }

    const options =
      element instanceof HTMLSelectElement
        ? Array.from(element.options).map((option) => ({
            value: option.value,
            label: clean(option.label || option.textContent),
          }))
        : [];

    const input = element as HTMLInputElement;
    const value =
      element instanceof HTMLInputElement && element.type === "checkbox"
        ? element.checked
          ? "on"
          : "off"
        : element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement
          ? element.value
          : element instanceof HTMLSelectElement
            ? element.value
            : element.innerText || "";
    const maxLength =
      element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement
        ? element.maxLength > 0
          ? element.maxLength
          : null
        : null;

    fields.push({
      id: fieldId,
      kind,
      label: labelFor(element),
      name: element.getAttribute("name") || "",
      element_id: element.id || "",
      placeholder: element.getAttribute("placeholder") || "",
      autocomplete: element.getAttribute("autocomplete") || "",
      required: Boolean(input.required),
      disabled: Boolean(input.disabled),
      read_only: Boolean(input.readOnly),
      options,
      current_value: value,
      max_length: maxLength,
      pattern: element.getAttribute("pattern") || "",
      section: "",
    });
  }

  const pageText = (document.body?.innerText || document.body?.textContent || "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 2000);

  return {
    url: location.href,
    title: document.title,
    content: pageText,
    fields,
  };
}

function markFilled(element: HTMLElement): void {
  element.style.outline = "2px solid #6d4aff";
  element.style.outlineOffset = "1px";
}

async function apply(actions: ApplyAction[]): Promise<ApplyResult[]> {
  const results: ApplyResult[] = [];

  for (const action of actions) {
    try {
      const result = await applyOne(action);
      results.push(result);
    } catch (error) {
      results.push({
        field_id: action.field_id,
        ok: false,
        value: "",
        error: error instanceof Error ? error.message : String(error),
      });
    }
    await sleep(35);
  }

  return results;
}

async function applyOne(action: ApplyAction): Promise<ApplyResult> {
  if (action.kind === "choose_radio") {
    const radios = queryAllDeep<HTMLInputElement>(
      `input[type="radio"][${GROUP_ATTR}="${escapeAttribute(action.field_id)}"]`,
    );
    const target =
      radios.find((radio) => radio.getAttribute(VALUE_ATTR) === action.value) ??
      radios.find((radio) => radio.value === action.value) ??
      radios.find((radio) => clean(labelFor(radio)) === clean(action.label));
    if (!target) throw new Error("Radio option not found.");
    target.click();
    if (!target.checked) {
      target.checked = true;
      target.dispatchEvent(new Event("input", { bubbles: true }));
      target.dispatchEvent(new Event("change", { bubbles: true }));
    }
    markFilled(target);
    return {
      field_id: action.field_id,
      ok: target.checked,
      value: target.getAttribute(VALUE_ATTR) || target.value,
      error: target.checked ? undefined : "The radio button did not stay selected.",
    };
  }

  const element = queryFirstDeep<HTMLElement>(
    `[${ID_ATTR}="${escapeAttribute(action.field_id)}"]`,
  );
  if (!element) throw new Error("Field not found on the page. Re-read the form and try again.");

  if (action.kind === "select_option") {
    if (!(element instanceof HTMLSelectElement)) throw new Error("Field is not a dropdown.");
    const option =
      Array.from(element.options).find((item) => item.value === action.value) ??
      Array.from(element.options).find(
        (item) => clean(item.label || item.textContent) === clean(action.label),
      );
    if (!option) throw new Error("Dropdown option not found.");
    element.value = option.value;
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    markFilled(element);
    return {
      field_id: action.field_id,
      ok: element.value === option.value,
      value: element.value,
      error: element.value === option.value ? undefined : "The dropdown did not keep the value.",
    };
  }

  if (element instanceof HTMLInputElement && element.type === "checkbox") {
    const normalized = action.value.trim().toLowerCase();
    let checked: boolean;
    if (["on", "true", "yes", "1"].includes(normalized)) checked = true;
    else if (["off", "false", "no", "0"].includes(normalized)) checked = false;
    else throw new Error("Checkbox value must be on or off.");
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "checked")?.set;
    setter?.call(element, checked);
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    markFilled(element);
    return {
      field_id: action.field_id,
      ok: element.checked === checked,
      value: element.checked ? "on" : "off",
      error: element.checked === checked ? undefined : "The checkbox did not keep the value.",
    };
  }

  if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) {
    const prototype =
      element instanceof HTMLTextAreaElement
        ? HTMLTextAreaElement.prototype
        : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(prototype, "value")?.set;
    setter?.call(element, action.value);
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    element.dispatchEvent(new Event("blur", { bubbles: true }));
    markFilled(element);
    return {
      field_id: action.field_id,
      ok: element.value === action.value,
      value: element.value,
      error: element.value === action.value ? undefined : "The field did not keep the value.",
    };
  }

  if (element.isContentEditable) {
    element.textContent = action.value;
    element.dispatchEvent(new Event("input", { bubbles: true }));
    markFilled(element);
    return {
      field_id: action.field_id,
      ok: (element.innerText || "").trim() === action.value.trim(),
      value: element.innerText || "",
    };
  }

  throw new Error("Unsupported field type.");
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export default defineUnlistedScript(() => {
  const marker = window as unknown as Record<string, unknown>;
  if (marker[MARKER]) return;
  marker[MARKER] = true;

  browser.runtime.onMessage.addListener((message: unknown, _sender, sendResponse) => {
    const data = message as { namespace?: string; kind?: string; actions?: ApplyAction[] } | null;
    if (!data || data.namespace !== "micropen") return;

    try {
      if (data.kind === "ping") {
        sendResponse({ ok: true });
        return;
      }
      if (data.kind === "collect") {
        sendResponse({ ok: true, snapshot: collect() });
        return;
      }
      if (data.kind === "apply") {
        apply(data.actions ?? [])
          .then((results) => sendResponse({ ok: true, results }))
          .catch((error) =>
            sendResponse({ ok: false, error: error instanceof Error ? error.message : String(error) }),
          );
        return true;
      }
    } catch (error) {
      sendResponse({
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      });
    }
  });
});
