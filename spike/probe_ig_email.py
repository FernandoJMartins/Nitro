#!/usr/bin/env python3
"""Probe: submete o e-mail no cadastro do IG e mostra para ONDE o IG diz que enviou."""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

from run_spike import UA_ANDROID, proxy_dict  # noqa: E402

cfg = json.load(open("config.json"))

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"], proxy=proxy_dict(cfg.get("proxy", "")))
    ctx = browser.new_context(user_agent=UA_ANDROID, viewport={"width": 412, "height": 915},
                              locale="pt-BR", timezone_id="America/Sao_Paulo")
    page = ctx.new_page()
    page.goto(cfg.get("instagram_email_url", "https://www.instagram.com/accounts/signup/email/"),
              wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    print("url inicial:", page.url)
    try:
        page.locator("input[type='email']").first.fill(cfg["email"])
        page.locator("div[role='button'][aria-label='Avançar']").first.click()
    except Exception as exc:  # noqa: BLE001
        print("falhou ao preencher/clicar:", exc)
    page.wait_for_timeout(8000)
    texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 600) : ''")
    print("url final:", page.url)
    print("texto:")
    print(texto)
    page.screenshot(path="probe_ig_email.png")
    browser.close()
