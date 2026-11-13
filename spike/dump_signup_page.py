#!/usr/bin/env python3
"""Mapeia as páginas reais do fluxo de cadastro do Instagram (sem comprar nada).

Visita cada URL do fluxo, espera o render e despeja inputs/selects/botões +
texto visível em out/signup_pages/ para a gente ajustar os seletores.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)

URLS = [
    "https://www.instagram.com/accounts/emailsignup/",
    "https://www.instagram.com/accounts/signup/phone/",
    "https://www.instagram.com/accounts/signup/name/",
    "https://www.instagram.com/accounts/signup/username/",
    "https://www.instagram.com/accounts/signup/password/",
    "https://www.instagram.com/accounts/signup/birthday/",
    "https://www.instagram.com/accounts/signup/code/",
]

out = Path("out/signup_pages")
out.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(
        user_agent=UA, viewport={"width": 412, "height": 915},
        locale="pt-BR", timezone_id="America/Sao_Paulo",
    )
    page = ctx.new_page()
    for i, url in enumerate(URLS):
        slug = url.rstrip("/").split("/")[-1] or "emailsignup"
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(4000)
            final = page.url
            campos = page.evaluate(
                "() => Array.from(document.querySelectorAll('input, select, button'))"
                ".map(e => ({tag: e.tagName, type: e.type, name: e.name, id: e.id,"
                " aria: e.getAttribute('aria-label'), placeholder: e.placeholder,"
                " value: (e.value||'').slice(0,60), text: (e.innerText||'').replace(/\\n/g,' ').slice(0,60),"
                " options: e.tagName==='SELECT' ? Array.from(e.options).slice(0,8).map(o=>({v:o.value,l:o.label})) : undefined}))"
            )
            texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 1500) : ''")
            registro = {"url": url, "final": final, "campos": campos, "texto": texto}
            (out / f"{i:02d}_{slug}.json").write_text(json.dumps(registro, indent=1, ensure_ascii=False), encoding="utf-8")
            page.screenshot(path=str(out / f"{i:02d}_{slug}.png"))
            print(f"[{i:02d}] {url} -> {final}  ({len(campos)} elementos interativos)")
        except Exception as exc:  # noqa: BLE001
            print(f"[{i:02d}] {url} FALHOU: {exc!r}")
    browser.close()
print("saída em", out)
