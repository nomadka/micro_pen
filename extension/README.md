# micro pen extension

The browser side of micro pen: a review-first fill panel and page chat for
Chrome and Firefox. It connects to the local daemon over
`ws://127.0.0.1:<port>` and only reads a page when you click **Fill** or ask
about the current page in chat.

## Build

```bash
npm install
npm run compile        # type-check
npm run build          # Chrome → .output/chrome-mv3
npm run build:firefox  # Firefox → .output/firefox-mv3
```

Load:

- Chrome: `chrome://extensions` → Developer mode → Load unpacked →
  `.output/chrome-mv3`.
- Firefox: `about:debugging#/runtime/this-firefox` → Load Temporary Add-on →
  `.output/firefox-mv3/manifest.json`.

See the repository [README](../README.md) and
[install guide](../docs/install.md) for the full setup.

## How it works

- `entrypoints/background.ts` owns the WebSocket, token/port settings and tab
  coordination.
- `entrypoints/reader.ts` is injected on demand with `scripting`. It collects
  field metadata and a visible page text excerpt, and applies approved actions.
- `entrypoints/panel/` is the side panel / sidebar UI, written with plain
  TypeScript and DOM APIs.
- `lib/protocol.ts` mirrors the daemon's wire types.

## Permissions

`storage`, `tabs`, `activeTab`, `scripting`, and `sidePanel` on Chrome.
`host_permissions` covers normal `http://*/*` and `https://*/*` pages so the
reader can run on the current page for fill and page chat; browser internal
pages remain blocked.

## Notes

- The Firefox build requires Firefox 140+ and is a temporary add-on until a
  signed package exists.
- The extension stores the pairing token in local browser storage.
- It never submits forms, fills passwords/payment data, ticks checkboxes or
  uploads files.
