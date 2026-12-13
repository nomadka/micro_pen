# micro pen

A private, local-first assistant that fills online forms with your own profile.
Everything runs on your computer. There is no account, no cloud service and no
telemetry.

Source: https://github.com/nomadka/micro_pen

**Stage 1 is usable.** You can write a profile, load the extension, review a
fill plan, apply it to a page, and keep a local screenshot and audit record.
The local language model arrives in stage 2; until then, mapping is
deterministic and every value comes from your profile.

## What it does

- Reads your profile from a plain Markdown file on your computer.
- Reads the form you are looking at only after you click **Fill this page**.
- Proposes a value for each field and explains where it came from.
- Waits for you to untick anything you do not want, then fills the page.
- Saves a screenshot and an audit record after filling.
- Never submits a form.
- Never fills passwords, card details, consent boxes or file uploads.
- Treats dates of birth, identity numbers and similar facts as high
  sensitivity: they start unticked and need your explicit approval each time.

## Quick start

### 1. Install the daemon

Python 3.12 or newer is required.

Linux and macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e "./daemon[dev]"
micro-pen init
micro-pen serve
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".\daemon[dev]"
micro-pen init
micro-pen serve
```

`micro-pen init` prints the path of your new profile. Open that file in any
text editor and fill in your details. `micro-pen serve` prints the port and a
pairing token; leave it running.

> On this development machine an existing environment lives in `micro_pen/`.
> Use `micro_pen/bin/micro-pen` from the repository root instead of activating
> `.venv`.

### 2. Build the extension

Node.js 20 or newer is required.

```bash
cd extension
npm install
npm run build          # Chrome
npm run build:firefox  # Firefox
```

Outputs:

- Chrome: `extension/.output/chrome-mv3`
- Firefox: `extension/.output/firefox-mv3`

### 3. Load it

**Chrome**

1. Open `chrome://extensions`.
2. Turn on **Developer mode**.
3. Click **Load unpacked** and choose `extension/.output/chrome-mv3`.
4. Click the micro pen toolbar icon. The side panel opens.

**Firefox**

1. Open `about:debugging#/runtime/this-firefox`.
2. Click **Load Temporary Add-on**.
3. Choose `extension/.output/firefox-mv3/manifest.json`.
4. Click the micro pen toolbar icon. The sidebar opens.

### 4. Connect and fill

1. In the panel, click **Settings**.
2. Paste the pairing token printed by `micro-pen serve`.
3. Check the port. It is `8765` unless that port was busy; the daemon prints
   the port it actually uses.
4. Open a normal web page with a form, click the micro pen icon on that tab,
   then click **Fill this page**.
5. Review every row. Untick anything you do not want. Click **Apply**.
6. Check the page yourself and submit it yourself.

To try it without using real data:

```bash
micro-pen init --demo --force
```

The demo profile is fictional.

## Where your data lives

| System  | Default folder                             |
| ------- | ------------------------------------------ |
| Linux   | `~/.local/share/micro-pen`                 |
| macOS   | `~/Library/Application Support/micro-pen`  |
| Windows | `%LOCALAPPDATA%\micro-pen`                 |

The folder contains `profile.md`, the audit database, screenshots and a private
`runtime.json`. Set `MICRO_PEN_DATA_DIR` to use a different folder.

## Documentation

Start at [docs/index.md](docs/index.md).

- [Install](docs/install.md)
- [Everyday use](docs/use.md)
- [Profile format](docs/profile.md)
- [Privacy and permissions](docs/privacy.md)
- [How it works](docs/how-it-works.md)
- [Features and limits](FEATURES.md)
- [Development](docs/develop.md)
- [Roadmap](docs/roadmap.md)

## Status

| Area | Stage 1 |
| --- | --- |
| Profile parsing | Done |
| Deterministic field mapping | Done |
| Chrome side panel | Done |
| Firefox sidebar | Done |
| Review before filling | Done |
| Screenshot + local audit log | Done |
| Local language model | Stage 2 |
| Reading documents from allowed folders | Stage 2 |
| File uploads | Not yet |
| Form submission | Never automatic |

Tested on Linux with Chromium 159 and Firefox 161. The daemon is written to be
cross-platform; Windows and macOS have not been exercised on this machine yet.

For development checks, run `cd daemon && pytest -q`, then
`python scripts/smoke.py --chrome` and `python scripts/reader_smoke.py` from the
repository root. See [docs/develop.md](docs/develop.md).

## Licence

MIT. See [LICENSE](LICENSE).
