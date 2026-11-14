#!/usr/bin/env python3
"""Probe: abre signup/phone no CHROME REAL (CDP) e dumpa texto + inputs."""
import json
import subprocess
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

CHROME = "/usr/bin/google-chrome"
PROFILE = "/root/chrome-perfil"
DEBUG_PORT = 9223

chrome = subprocess.Popen([
    CHROME, f"--remote-debugging-port={DEBUG_PORT}", f"--user-data-dir={PROFILE}",
    "--proxy-server=http://127.0.0.1:8888", "--no-sandbox", "--no-first-run",
    "--no-default-browser-check", "--window-size=430,930",
])
for _ in range(40):
    try:
        requests.get(f"http://127.0.0.1:{DEBUG_PORT}/json/version", timeout=2)
        break
    except Exception:  # noqa: BLE001
        time.sleep(1)

out = Path("out/chrome_probe")
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{DEBUG_PORT}")
    ctx = browser.contexts[0]
    page = ctx.new_page()
    page.set_default_timeout(30000)
    page.goto("https://www.instagram.com/accounts/signup/phone/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)
    texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 800) : ''")
    campos = page.evaluate(
        "() => Array.from(document.querySelectorAll('input, select, button, [role=button]')).map(e => ({"
        "tag: e.tagName, type: e.type, name: e.name, id: e.id, aria: e.getAttribute('aria-label'),"
        "placeholder: e.placeholder, text: (e.innerText||'').trim().slice(0,40)}))"
    )
    print("url:", page.url)
    print("texto:", texto)
    print("campos:", json.dumps(campos, indent=1, ensure_ascii=False))
    page.screenshot(path=str(out / "chrome_signup.png"))
    browser.close()
chrome.terminate()
