#!/usr/bin/env python3
"""Probe do formulário DESKTOP (emailsignup) no Chrome real: inputs, labels, birthday."""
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
DEBUG_PORT = 9224

chrome = subprocess.Popen([
    CHROME, f"--remote-debugging-port={DEBUG_PORT}", f"--user-data-dir={PROFILE}",
    "--proxy-server=http://127.0.0.1:8888", "--no-sandbox", "--no-first-run",
    "--no-default-browser-check", "--window-size=1200,900",
])
for _ in range(40):
    try:
        requests.get(f"http://127.0.0.1:{DEBUG_PORT}/json/version", timeout=2)
        break
    except Exception:  # noqa: BLE001
        time.sleep(1)

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{DEBUG_PORT}")
    ctx = browser.contexts[0]
    page = ctx.new_page()
    page.set_default_timeout(30000)
    page.goto("https://www.instagram.com/accounts/emailsignup/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)
    print("url:", page.url)
    labels = page.evaluate(
        "() => Array.from(document.querySelectorAll('label')).map(l => ({text: l.innerText.trim().slice(0,40), for: l.htmlFor}))"
    )
    print("labels:", json.dumps(labels, indent=1, ensure_ascii=False))
    inputs = page.evaluate(
        "() => Array.from(document.querySelectorAll('input, select, [role=combobox], [role=button]')).map(e => ({"
        "tag: e.tagName, type: e.type, name: e.name, id: e.id, role: e.getAttribute('role'),"
        "aria: e.getAttribute('aria-label'), title: e.title, text: (e.innerText||'').trim().slice(0,40)}))"
    )
    print("interativos:", json.dumps(inputs, indent=1, ensure_ascii=False)[:3000])
    # HTML em volta de "Month" (nascimento)
    html_bday = page.evaluate(
        "() => {"
        "  const el = Array.from(document.querySelectorAll('span,label,div')).find(e => (e.innerText||'').trim() === 'Month');"
        "  return el ? el.parentElement.parentElement.outerHTML.slice(0, 2500) : 'não achei Month';"
        "}"
    )
    print("html do nascimento:", html_bday)
    page.screenshot(path="out/chrome_probe/desktop_signup.png")
    browser.close()
chrome.terminate()
