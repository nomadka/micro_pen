"""Extended Chrome smoke test for the injected page reader.

This check uses a local form and a temporary copy of the Chrome build with a
test-only host permission. Production builds keep `activeTab`-only access.

    python scripts/reader_smoke.py

It verifies that reader.js:

- collects labels, kinds and real dropdown/radio options;
- produces a daemon plan for the page;
- applies text, textarea, date, select and radio actions;
- leaves the consent checkbox and file input alone;
- reads the resulting DOM values back correctly.

The test does not submit the form.
"""

from __future__ import annotations

import functools
import http.server
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from smoke import (  # noqa: E402
    CHROME_BUILD,
    TOKEN,
    Daemon,
    cdp_eval,
    find_chromium,
    free_port,
    http_json,
    wait_for,
)

FORM = """<!doctype html>
<html><head><meta charset="utf-8"><title>Reader test</title></head>
<body>
<h1>Job application</h1>
<form>
  <p><label for="first">First name</label><input id="first" name="firstName" autocomplete="given-name"></p>
  <p><label>Last name <input id="last" name="lastName"></label></p>
  <p><label for="email">Email address</label><input id="email" name="email" type="email"></p>
  <p><label for="phone">Mobile number</label><input id="phone" name="phone" type="tel"></p>
  <p><label for="dob">Date of birth</label><input id="dob" name="dob" type="date"></p>
  <p><label for="country">Country</label>
    <select id="country" name="country">
      <option value="">Please choose</option>
      <option value="FR">France</option>
      <option value="GB">United Kingdom</option>
    </select></p>
  <fieldset>
    <legend>Gender</legend>
    <label><input type="radio" name="gender" value="M"> Male</label>
    <label><input type="radio" name="gender" value="F"> Female</label>
  </fieldset>
  <p><label for="about">About me</label><textarea id="about" name="about"></textarea></p>
  <p><label><input id="terms" type="checkbox" name="terms"> I agree to the terms</label></p>
  <p><label for="cv">Upload your CV</label><input id="cv" type="file" name="cv"></p>
</form>
</body></html>
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: ANN002 - silence test server
        pass


def main() -> int:
    chromium = find_chromium()
    if chromium is None:
        raise RuntimeError("No Chromium/Chrome binary found. Set CHROMIUM=/path/to/binary.")
    if not CHROME_BUILD.is_dir():
        raise RuntimeError(f"Missing Chrome build: {CHROME_BUILD}. Run npm run build.")

    daemon = Daemon()
    daemon.start()
    server = None
    browser = None
    test_build = ROOT / "extension/.output/chrome-reader-test"
    profile = None
    log = None
    site = None
    try:
        site = Path(tempfile.mkdtemp(prefix="micro-pen-reader-site-"))
        (site / "form.html").write_text(FORM, encoding="utf-8")
        handler = functools.partial(QuietHandler, directory=str(site))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        site_port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        page_url = f"http://127.0.0.1:{site_port}/form.html"

        shutil.rmtree(test_build, ignore_errors=True)
        shutil.copytree(CHROME_BUILD, test_build)
        manifest = json.loads((test_build / "manifest.json").read_text(encoding="utf-8"))
        manifest["host_permissions"] = ["http://127.0.0.1/*"]
        (test_build / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        debug_port = free_port()
        profile = Path(tempfile.mkdtemp(prefix="micro-pen-reader-chrome-"))
        log = open(profile / "chromium.log", "w")
        browser = subprocess.Popen(
            [
                chromium,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                f"--user-data-dir={profile}",
                f"--disable-extensions-except={test_build}",
                f"--load-extension={test_build}",
                f"--remote-debugging-port={debug_port}",
                "about:blank",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )

        def extension_worker():
            targets = http_json(f"http://127.0.0.1:{debug_port}/json/list")
            for target in targets:
                if target["type"] != "service_worker":
                    continue
                try:
                    name = cdp_eval(
                        target["webSocketDebuggerUrl"],
                        "chrome.runtime.getManifest().name",
                    )
                except Exception:
                    continue
                if name == "micro pen":
                    return target
            return None

        worker = wait_for(extension_worker, 20, "service worker")
        http_json(f"http://127.0.0.1:{debug_port}/json/new?{page_url}", "PUT")

        def page_target():
            targets = http_json(f"http://127.0.0.1:{debug_port}/json/list")
            for target in targets:
                if target["type"] == "page" and target["url"].startswith(page_url):
                    return target
            return None

        page = wait_for(page_target, 15, "form page")
        wait_for(
            lambda: cdp_eval(page["webSocketDebuggerUrl"], "document.readyState")
            == "complete",
            10,
            "form load",
        )
        time.sleep(0.5)

        collected = cdp_eval(
            worker["webSocketDebuggerUrl"],
            f"""
            (async () => {{
              const tabs = await chrome.tabs.query({{}});
              const tab = tabs.find(t => t.url === "{page_url}");
              await chrome.scripting.executeScript({{target: {{tabId: tab.id}}, files: ["reader.js"]}});
              const response = await chrome.tabs.sendMessage(tab.id, {{namespace: "micropen", kind: "collect"}});
              return {{tabId: tab.id, response}};
            }})()
            """,
        )
        snapshot = collected["response"]["snapshot"]
        tab_id = collected["tabId"]
        assert len(snapshot["fields"]) == 10, len(snapshot["fields"])
        by_label = {field["label"]: field for field in snapshot["fields"]}
        assert by_label["First name"]["kind"] == "text"
        assert by_label["Country"]["kind"] == "select"
        assert by_label["Gender"]["kind"] == "radio"
        assert len(by_label["Gender"]["options"]) == 2
        print("reader: 10 fields, select and radio options collected")

        with connect(
            f"ws://127.0.0.1:{daemon.port}/ws",
            origin="chrome-extension://reader-test",
            open_timeout=5,
        ) as ws:
            ws.send(json.dumps({"type": "auth", "token": TOKEN}))
            assert json.loads(ws.recv(timeout=5))["type"] == "hello"
            ws.send(
                json.dumps(
                    {
                        "type": "plan.request",
                        "id": "plan",
                        "payload": {"snapshot": snapshot},
                    }
                )
            )
            plan = json.loads(ws.recv(timeout=10))["plan"]

        proposals = plan["proposals"]
        assert {p["label"] for p in proposals} >= {
            "First name",
            "Last name",
            "Email address",
            "Mobile number",
            "Date of birth",
            "Country",
            "Gender",
            "About me",
        }
        unresolved = {item["label"] for item in plan["unresolved"]}
        assert {"I agree to the terms", "Upload your CV"} <= unresolved
        print(f"plan: {len(proposals)} proposals, {len(unresolved)} unresolved")

        actions = [
            {
                "field_id": proposal["field_id"],
                "kind": proposal["action"],
                "value": proposal["value"],
                "label": proposal.get("option_label"),
            }
            for proposal in proposals
        ]
        applied = cdp_eval(
            worker["webSocketDebuggerUrl"],
            f"""
            (async () => {{
              return await chrome.tabs.sendMessage({tab_id}, {{
                namespace: "micropen", kind: "apply", actions: {json.dumps(actions)}
              }});
            }})()
            """,
        )
        assert applied["ok"] and all(item["ok"] for item in applied["results"]), applied
        print(f"apply: {len(applied['results'])} fields verified")

        values = cdp_eval(
            page["webSocketDebuggerUrl"],
            """({
              first: document.getElementById("first").value,
              last: document.getElementById("last").value,
              email: document.getElementById("email").value,
              phone: document.getElementById("phone").value,
              dob: document.getElementById("dob").value,
              country: document.getElementById("country").value,
              gender: document.querySelector("input[name=gender]:checked")?.value,
              about: document.getElementById("about").value,
              terms: document.getElementById("terms").checked,
            })""",
        )
        assert values["first"] == "Jane"
        assert values["last"] == "Doe"
        assert values["email"] == "jane.doe@example.com"
        assert values["phone"] == "+44 7700 900123"
        assert values["dob"] == "1990-04-12"
        assert values["country"] == "GB"
        assert values["gender"] == "F"
        assert values["terms"] is False
        assert "data analyst" in values["about"].casefold()
        print("reader: DOM values and consent state verified")
        print("READER SMOKE OK")
        return 0
    finally:
        if browser:
            browser.terminate()
            try:
                browser.wait(timeout=5)
            except subprocess.TimeoutExpired:
                browser.kill()
        if server:
            server.shutdown()
        daemon.stop()
        shutil.rmtree(test_build, ignore_errors=True)
        if log:
            log.close()
        if profile:
            shutil.rmtree(profile, ignore_errors=True)
        if site:
            shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
