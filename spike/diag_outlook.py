#!/usr/bin/env python3
"""Diagnóstico do login do Outlook: dumpa cada etapa (e-mail → senha → desafio)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

from run_spike import UA_ANDROID  # noqa: E402

cfg = json.load(open("config.json"))
out = Path("out/diag_outlook")
out.mkdir(parents=True, exist_ok=True)


def dump(page, nome):
    page.screenshot(path=str(out / f"{nome}.png"))
    try:
        texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 1200) : ''")
    except Exception:  # noqa: BLE001
        texto = ""
    (out / f"{nome}.txt").write_text(f"url: {page.url}\n\n{texto}", encoding="utf-8")
    print(f"--- {nome} --- url={page.url}")
    print(texto[:500])
    print()


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(user_agent=UA_ANDROID, viewport={"width": 412, "height": 915},
                              locale="pt-BR", timezone_id="America/Sao_Paulo")
    page = ctx.new_page()
    page.goto("https://login.live.com/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    dump(page, "00_inicial")
    try:
        page.locator("input[name='loginfmt']").first.fill(cfg["email"])
        page.locator("#idSIButton9").first.click()
    except Exception as exc:  # noqa: BLE001
        print("falhou ao preencher e-mail:", exc)
    page.wait_for_timeout(5000)
    dump(page, "01_apos_email")
    browser.close()
