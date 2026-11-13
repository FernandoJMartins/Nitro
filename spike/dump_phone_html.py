#!/usr/bin/env python3
"""Captura o HTML da página de telefone do cadastro (campo + botão 'Avançar')."""
from playwright.sync_api import sync_playwright

UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(user_agent=UA, viewport={"width": 412, "height": 915},
                              locale="pt-BR", timezone_id="America/Sao_Paulo")
    page = ctx.new_page()
    page.goto("https://www.instagram.com/accounts/signup/phone/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    # HTML do "formulário" inteiro (limitado) + atributos do botão com texto Avançar
    form_html = page.evaluate(
        "() => { const f = document.querySelector('form'); return f ? f.outerHTML.slice(0, 6000) : 'SEM <form>'; }"
    )
    avancar = page.evaluate(
        "() => Array.from(document.querySelectorAll('*')).filter(e => (e.innerText||'').trim() === 'Avançar')"
        ".map(e => ({tag: e.tagName, role: e.getAttribute('role'), cls: (e.className||'').toString().slice(0,80), attrs: Array.from(e.attributes).reduce((a, x) => (a[x.name]=x.value.slice(0,60), a), {})}))"
    )
    inputs = page.evaluate(
        "() => Array.from(document.querySelectorAll('input')).map(e => ({type: e.type, aria: e.getAttribute('aria-label'), auto: e.getAttribute('autocomplete'), name: e.name}))"
    )
    with open("out/signup_pages/phone_form.html", "w", encoding="utf-8") as f:
        f.write(form_html)
    print("inputs:", inputs)
    print("avançar:", avancar)
    print("form html salvo em out/signup_pages/phone_form.html")
    browser.close()
