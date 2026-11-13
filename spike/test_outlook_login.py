#!/usr/bin/env python3
"""Testa SOZINHO o login do Outlook + varredura do inbox (sem cadastro no IG)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

from outlook_reader import UA_MS, _scan_ig, login_outlook  # noqa: E402

cfg = json.load(open("config.json"))

UA_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(user_agent=UA_DESKTOP, viewport={"width": 1366, "height": 900},
                              locale="pt-BR", timezone_id="America/Sao_Paulo")
    page = ctx.new_page()
    ok = login_outlook(page, cfg)
    print("login_outlook:", ok, "| url:", page.url)
    page.wait_for_timeout(4000)
    try:
        page.goto("https://outlook.live.com/mail/", wait_until="domcontentloaded", timeout=45000)
    except Exception as exc:  # noqa: BLE001
        print("goto /mail/ falhou:", exc)
    page.wait_for_timeout(6000)
    print("url final:", page.url)
    page.screenshot(path="outlook_teste.png")
    matches = _scan_ig(page)
    print("e-mails IG encontrados:", len(matches))
    for m in matches[:5]:
        print("  label:", m["label"])
        print("  code :", m["code"])
    browser.close()
