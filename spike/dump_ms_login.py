#!/usr/bin/env python3
"""Dumpa os inputs/buttons reais da página de login da Microsoft."""
import sys

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

from run_spike import UA_ANDROID  # noqa: E402

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(user_agent=UA_ANDROID, viewport={"width": 412, "height": 915},
                              locale="pt-BR", timezone_id="America/Sao_Paulo")
    page = ctx.new_page()
    page.goto("https://login.live.com/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    elementos = page.evaluate(
        "() => Array.from(document.querySelectorAll('input, button, [role=button]')).map(e => ({"
        "tag: e.tagName, type: e.type, name: e.name, id: e.id,"
        " aria: e.getAttribute('aria-label'), placeholder: e.placeholder, text: (e.innerText||'').trim().slice(0,40)}))"
    )
    for e in elementos:
        print(e)
    browser.close()
