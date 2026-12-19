"""Extended Chrome smoke test for the injected page reader.

This check uses a local form and the production Chrome build, which requests
host access to normal http/https pages.

    python scripts/reader_smoke.py

It verifies that reader.js:

- collects labels, kinds, real dropdown/radio options and visible page text;
- produces a daemon plan for the page;
- applies text, textarea, date, select and radio actions;
- confirms preference checkboxes and leaves consent/file fields alone;
- reads the resulting DOM values back across frames and shadow DOM.

The test does not submit the form.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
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
  <p><label><input id="newsletter" type="checkbox" name="newsletter"> Subscribe to newsletter</label></p>
  <p><label for="cv">Upload your CV</label><input id="cv" type="file" name="cv"></p>
</form>
<div id="shadow-host"></div>
<iframe id="app-frame" src="FRAME_URL" title="Embedded application"></iframe>
<script>
  const host = document.getElementById("shadow-host");
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = '<label for="portfolio">Portfolio URL</label><input id="portfolio" name="portfolio">';
</script>
</body></html>
"""

FRAME = """<!doctype html>
<html><head><meta charset="utf-8"><title>Embedded section</title></head>
<body>
  <p><label for="cover">Cover letter</label><textarea id="cover" name="cover"></textarea></p>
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

    # Repeatable: never call a developer's live local model from this smoke test.
    os.environ["MICRO_PEN_OLLAMA_URL"] = "http://127.0.0.1:9"
    os.environ["MICRO_PEN_LM_STUDIO_URL"] = "http://127.0.0.1:9"
    os.environ["MICRO_PEN_LLAMA_CPP_URL"] = "http://127.0.0.1:9"
    daemon = Daemon()
    daemon.start()
    server = None
    browser = None
    profile = None
    log = None
    site = None
    try:
        site = Path(tempfile.mkdtemp(prefix="micro-pen-reader-site-"))
        (site / "frame.html").write_text(FRAME, encoding="utf-8")
        handler = functools.partial(QuietHandler, directory=str(site))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        site_port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        page_url = f"http://127.0.0.1:{site_port}/form.html"
        frame_url = f"http://localhost:{site_port}/frame.html"
        (site / "form.html").write_text(FORM.replace("FRAME_URL", frame_url), encoding="utf-8")

        manifest = json.loads((CHROME_BUILD / "manifest.json").read_text(encoding="utf-8"))
        assert {"http://*/*", "https://*/*"} <= set(manifest.get("host_permissions", []))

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
                f"--disable-extensions-except={CHROME_BUILD}",
                f"--load-extension={CHROME_BUILD}",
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

        extension_id = worker["url"].split("/")[2]
        panel = wait_for(
            lambda: http_json(
                f"http://127.0.0.1:{debug_port}/json/new?chrome-extension://{extension_id}/panel.html",
                "PUT",
            ),
            10,
            "panel target",
        )
        wait_for(
            lambda: cdp_eval(panel["webSocketDebuggerUrl"], "document.readyState")
            == "complete",
            10,
            "panel load",
        )
        time.sleep(1.0)
        collected = cdp_eval(
            panel["webSocketDebuggerUrl"],
            f"""
            (async () => {{
              const tabs = await chrome.tabs.query({{}});
              const tab = tabs.find(t => t.url === "{page_url}");
              await chrome.tabs.update(tab.id, {{active: true}});
              const response = await chrome.runtime.sendMessage({{namespace: "micropen", kind: "collect"}});
              return {{tabId: tab.id, response}};
            }})()
            """,
        )
        assert collected["response"].get("ok"), collected
        snapshot = collected["response"]["snapshot"]
        assert len(snapshot["fields"]) == 13, [f["label"] for f in snapshot["fields"]]
        by_label = {field["label"]: field for field in snapshot["fields"]}
        assert by_label["First name"]["kind"] == "text"
        assert by_label["Country"]["kind"] == "select"
        assert by_label["Gender"]["kind"] == "radio"
        assert len(by_label["Gender"]["options"]) == 2
        assert by_label["Portfolio URL"]["kind"] == "text"
        assert by_label["Cover letter"]["kind"] == "textarea"
        assert "Job application" in snapshot["content"]
        assert "Subscribe to newsletter" in snapshot["content"]
        ids = [field["id"] for field in snapshot["fields"]]
        assert any(field_id.startswith("0:") for field_id in ids)
        assert any(not field_id.startswith("0:") for field_id in ids)
        print("reader: 13 fields across top document, shadow DOM and cross-origin iframe collected")

        with connect(
            f"ws://127.0.0.1:{daemon.port}/ws",
            origin="chrome-extension://reader-test",
            open_timeout=5,
        ) as ws:
            ws.send(json.dumps({"type": "auth", "token": TOKEN}))
            assert json.loads(ws.recv(timeout=5))["type"] == "hello"
            for request_id, key, value in (
                ("pref", "preferences.newsletter", True),
                ("cover", "custom.cover_letter", "I would love to join your team."),
            ):
                ws.send(
                    json.dumps(
                        {
                            "type": "profile.set",
                            "id": request_id,
                            "payload": {"key": key, "value": value},
                        }
                    )
                )
                assert json.loads(ws.recv(timeout=5))["type"] == "profile.set"
            ws.send(
                json.dumps(
                    {
                        "type": "plan.request",
                        "id": "plan",
                        "payload": {"snapshot": snapshot},
                    }
                )
            )
            plan = json.loads(ws.recv(timeout=60))["plan"]

        proposals = plan["proposals"]
        by_label = {p["label"]: p for p in proposals}
        assert set(by_label) >= {
            "First name",
            "Last name",
            "Email address",
            "Mobile number",
            "Date of birth",
            "Country",
            "Gender",
            "About me",
            "Portfolio URL",
            "Subscribe to newsletter",
            "Cover letter",
        }
        assert by_label["Subscribe to newsletter"]["value"] == "on"
        assert by_label["Subscribe to newsletter"]["option_label"] == "checked"
        assert by_label["Subscribe to newsletter"]["requires_confirmation"] is True
        assert by_label["Cover letter"]["value"] == "I would love to join your team."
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
            panel["webSocketDebuggerUrl"],
            """
            (async () => {
              const tabs = await chrome.tabs.query({});
              const tab = tabs.find(t => t.url === "%s");
              await chrome.tabs.update(tab.id, {active: true});
              return await chrome.runtime.sendMessage({
                namespace: "micropen",
                kind: "apply",
                actions: %s,
              });
            })()
            """
            % (page_url, json.dumps(actions)),
        )
        assert applied.get("ok"), applied
        results = applied["results"]
        assert len(results) == len(actions), results
        failed = [item for item in results if not item.get("ok")]
        assert not failed, failed
        print(f"apply: {len(results)} fields filled")

        cover = by_label["Cover letter"]
        assert cover["field_id"].split(":", 1)[0] != "0"
        cover_result = next(
            item for item in results if item["field_id"] == cover["field_id"]
        )
        assert cover_result["value"] == "I would love to join your team."

        state = cdp_eval(
            page["webSocketDebuggerUrl"],
            """
            ({
              first: document.getElementById("first").value,
              last: document.getElementById("last").value,
              country: document.getElementById("country").value,
              gender: document.querySelector("input[name=gender]:checked")?.value || "",
              newsletter: document.getElementById("newsletter").checked,
              terms: document.getElementById("terms").checked,
              portfolio: document.getElementById("shadow-host").shadowRoot
                .getElementById("portfolio").value,
            })
            """,
        )
        assert state["first"] == by_label["First name"]["value"]
        assert state["last"] == by_label["Last name"]["value"]
        assert state["country"] == by_label["Country"]["value"]
        assert state["gender"] == "F"
        assert state["newsletter"] is True
        assert state["terms"] is False
        assert state["portfolio"] == by_label["Portfolio URL"]["value"]
        print("reader: applied values verified in DOM, shadow DOM and iframe")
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
        if log:
            log.close()
        if profile:
            shutil.rmtree(profile, ignore_errors=True)
        if site:
            shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
