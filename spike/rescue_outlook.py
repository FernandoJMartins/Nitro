#!/usr/bin/env python3
"""Resgate: loga no Outlook, acha o código do Instagram e escreve em codigo_email.txt
(para o run_spike em fallback manual continuar)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

from outlook_reader import esperar_codigo, login_outlook  # noqa: E402
from run_spike import UA_ANDROID, proxy_dict  # noqa: E402

cfg = json.load(open("config.json"))
out = Path("out")

with sync_playwright() as p:
    # SEM proxy: o provedor residencial bloqueia login.live.com; o inbox não
    # precisa do mesmo IP do cadastro — sair direto pelo IP de casa resolve.
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(
        user_agent=UA_ANDROID, viewport={"width": 412, "height": 915},
        locale="pt-BR", timezone_id="America/Sao_Paulo",
    )
    page = ctx.new_page()
    ok = False
    for tentativa in range(3):
        try:
            if login_outlook(page, cfg):
                ok = True
                break
        except Exception as exc:  # noqa: BLE001
            print(f"tentativa {tentativa} falhou: {exc!r}")
            time.sleep(5)
    if not ok:
        print("login no outlook falhou")
        browser.close()
        sys.exit(1)
    try:
        page.wait_for_url("**outlook.live.com**", timeout=60000)
    except Exception as exc:  # noqa: BLE001
        print(f"nao chegamos no outlook.live.com: {page.url} ({exc!r})")
    page.wait_for_timeout(5000)
    page.screenshot(path=str(out / "outlook_rescue.png"))
    codigo = esperar_codigo(page, 8)
    if codigo:
        Path("codigo_email.txt").write_text(codigo)
        print("codigo salvo em codigo_email.txt:", codigo)
    else:
        print("codigo do Instagram nao encontrado no inbox")
        browser.close()
        sys.exit(2)
    browser.close()
