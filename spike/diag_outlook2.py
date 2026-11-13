#!/usr/bin/env python3
"""Diagnóstico: o que o login.live mostra DEPOIS de enviar o e-mail."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

from outlook_reader import UA_MS  # noqa: E402

cfg = json.load(open("config.json"))
out = Path("out/diag_outlook")
out.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(user_agent=UA_MS, viewport={"width": 412, "height": 915},
                              locale="pt-BR", timezone_id="America/Sao_Paulo")
    page = ctx.new_page()
    page.goto("https://login.live.com/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    page.locator("#usernameEntry").first.fill(cfg["email"])
    page.locator("button[type='submit']").first.click()
    for i, espera in enumerate([3, 6, 12]):
        page.wait_for_timeout(espera * 1000)
        texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 800) : ''")
        campos = page.evaluate(
            "() => Array.from(document.querySelectorAll('input, button')).map(e => ({"
            "tag: e.tagName, type: e.type, id: e.id, name: e.name, text: (e.innerText||'').trim().slice(0,40)}))"
        )
        print(f"=== após {espera}s — url: {page.url}")
        print(texto[:400])
        print("campos:", campos)
        print()
        page.screenshot(path=str(out / f"pos_email_{i}.png"))
    browser.close()
