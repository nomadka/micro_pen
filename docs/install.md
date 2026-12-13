# Install

micro pen has two pieces:

1. a small Python daemon that holds your profile and builds fill plans;
2. a browser extension that shows the side panel and talks to the daemon.

The daemon listens only on your own computer. The extension is a normal
unpacked extension; no store account is needed.

## What you need

- Python 3.12 or newer (tested with 3.14).
- Node.js 20 or newer and npm (tested with Node 22).
- Google Chrome 114 or newer, or Firefox 140 or newer.
- A normal user account on Linux, macOS or Windows.

No GPU is needed for stage 1. Stage 2 is designed to run on CPU as well.

## 1. Get the code

Put the project folder wherever you keep code. The commands below assume you
are in the repository root, next to `daemon/` and `extension/`.

If you received the project as an archive, unpack it first. If it is a git
clone, use that clone.

## 2. Create the Python environment

Linux and macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e "./daemon[dev]"
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".\daemon[dev]"
```

If PowerShell blocks the activation script, run this once for your user
account and open a new terminal:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

The `[dev]` extra installs pytest and the test client. It is fine to use it for
normal use.

> **Existing environment on the development machine:** this checkout already
> has an environment in `micro_pen/`. Do not create another one. From the
> repository root, use `micro_pen/bin/micro-pen`, or activate it with
> `source micro_pen/bin/activate`.

Check the installation:

```bash
micro-pen version
micro-pen doctor
```

`doctor` is allowed to report missing pieces at this stage. It checks the data
folder, the profile, the preferred port and any local model runtimes it can
find.

## 3. Create your profile

```bash
micro-pen init
```

This creates `profile.md` in your data folder and prints the full path. Open
that file in any text editor. The format is explained in
[profile format](profile.md).

To try the app with fictional data first:

```bash
micro-pen init --demo --force
```

`--force` replaces an existing profile. Do not use it after you have entered
real details unless you have a backup.

## 4. Build the extension

```bash
cd extension
npm install
npm run build
npm run build:firefox
```

Outputs:

- `extension/.output/chrome-mv3` for Chrome;
- `extension/.output/firefox-mv3` for Firefox.

`npm install` runs `wxt prepare`, which generates TypeScript types. If it fails,
make sure you are inside `extension/` and that the entrypoints folder exists.

## 5. Load the extension

### Chrome

1. Open `chrome://extensions`.
2. Turn on **Developer mode** in the top-right corner.
3. Click **Load unpacked**.
4. Select `extension/.output/chrome-mv3`.
5. Optionally pin micro pen to the toolbar.
6. Click the micro pen icon on a normal web page. The side panel opens.

Chrome grants temporary access to the current tab when you click the toolbar
icon. If you switch tabs, click the icon on the new tab before filling.

### Firefox

1. Open `about:debugging#/runtime/this-firefox`.
2. Click **Load Temporary Add-on**.
3. Select `extension/.output/firefox-mv3/manifest.json`.
4. Click the micro pen icon on a normal web page. The sidebar opens.

Firefox treats this as a temporary add-on and removes it when Firefox closes.
Load it again after a restart. A signed package is a later release task.

> Firefox for Android is not supported. The manifest declares the desktop
> minimum version.

## 6. Connect the panel to the daemon

Start the daemon in a terminal:

```bash
micro-pen serve
```

It prints something like:

```text
micro pen daemon 0.1.0
  data      /home/you/.local/share/micro-pen
  profile   /home/you/.local/share/micro-pen/profile.md
  listening ws://127.0.0.1:8765/ws
  token     a-long-random-token
```

In the extension:

1. Click **Settings**.
2. Paste the token.
3. Set the port to the number printed by the daemon. It is `8765` unless that
   port was busy.
4. Click **Save and connect**. The status dot turns green when the daemon
   answers.

The token is stored in the extension's local browser storage. It is a local
pairing secret, not a cloud login.

## Updating

After pulling new code:

```bash
source .venv/bin/activate
pip install -e "./daemon[dev]"
cd extension
npm install
npm run build
npm run build:firefox
```

Then click **Reload** on `chrome://extensions`, or load the Firefox add-on
again. Restart `micro-pen serve`.

## Where the files are

| System  | Data folder                                |
| ------- | ------------------------------------------ |
| Linux   | `~/.local/share/micro-pen`                 |
| macOS   | `~/Library/Application Support/micro-pen`  |
| Windows | `%LOCALAPPDATA%\micro-pen`                 |

Contents:

- `profile.md` — your facts and free-text sections;
- `audit.sqlite3` — local session/event history;
- `screenshots/` — screenshots captured after applying a plan;
- `runtime.json` — port, process id and pairing token (mode `0600` on POSIX).

You can move the whole folder. Set `MICRO_PEN_DATA_DIR` to point at another
location, for example:

```bash
MICRO_PEN_DATA_DIR="$HOME/private/micro-pen" micro-pen serve
```

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `micro-pen: command not found` | Environment not active or install failed | Activate the environment, run `pip install -e "./daemon[dev]"` again |
| Panel says "daemon did not answer" | Daemon stopped, wrong port, or firewall | Run `micro-pen serve`; check the printed port in Settings |
| "Pairing token rejected" | Token from an older run or another data folder | Run `micro-pen token`, paste the new value |
| "Cannot access contents of this page" | The tab was not granted access | Click the micro pen icon on that tab, then try again |
| Browser page is off limits | Chrome/Firefox internal page | Open a normal `http` or `https` page |
| Port `8765` busy | Another program uses it | Let the daemon choose the next free port and update Settings |
| Firefox add-on disappeared | Temporary add-on was unloaded | Load it again from `about:debugging` |
| Profile changes not visible | Daemon reads a different folder | Check the `data` path printed by `micro-pen serve` |

Next: [everyday use](use.md).
