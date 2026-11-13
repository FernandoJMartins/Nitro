#!/usr/bin/env python3
"""Leitor automático do inbox do Outlook/Hotmail para o spike.

Usa o MESMO navegador do cadastro: loga no login.live.com com e-mail/senha,
responde o desafio TOTP se aparecer (mesmo algoritmo do KeyVault), e fica
varrendo a lista de e-mails até achar o código de 6 dígitos do Instagram.
"""
import base64
import hashlib
import hmac
import logging
import re
import struct
import time

LOG = logging.getLogger("spike.outlook")

UA_MS = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)


def totp_code(secret: str) -> str | None:
    """TOTP RFC 6238 (SHA1, 6 dígitos, período 30s) a partir do segredo base32."""
    s = (secret or "").replace(" ", "").upper()
    if not s:
        return None
    try:
        key = base64.b32decode(s + "=" * ((8 - len(s) % 8) % 8))
    except Exception:  # noqa: BLE001
        return None
    counter = int(time.time()) // 30
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def _click(page, selectors, timeout_ms=8000) -> bool:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            try:
                loc.click()
            except Exception:  # noqa: BLE001
                loc.evaluate("el => el.click()")
            return True
        except Exception:  # noqa: BLE001
            continue
    return False


def _fill(page, selectors, value, timeout_ms=8000) -> bool:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            loc.fill(value)
            return True
        except Exception:  # noqa: BLE001
            continue
    return False


def login_outlook(page, cfg) -> bool:
    """Login no Outlook: e-mail → senha → TOTP (se pedir) → 'ficar conectado?' Não.
    Selectors do login NOVO da Microsoft (usernameEntry / passwordEntry)."""
    page.goto("https://login.live.com/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(3500)
    if not _fill(page, ["#usernameEntry", "input[type='email']"], cfg["email"], 20000):
        LOG.warning("campo de e-mail do login.live não apareceu")
        return False
    _click(page, ["button[type='submit']", "#idSIButton9"])
    page.wait_for_timeout(4000)
    # a MS pode oferecer verificação por e-mail alternativo — trocar para senha
    _click(page, ["text=Use sua senha", "text=Use your password"], 5000)
    page.wait_for_timeout(3000)
    if not _fill(page, ["#passwordEntry", "input[type='password']"], cfg["email_password"], 20000):
        LOG.warning("campo de senha do login.live não apareceu")
        return False
    _click(page, ["button[type='submit']", "#idSIButton9"])
    page.wait_for_timeout(5000)
    # desafio TOTP (proteção de conta) — só aparece quando a MS pede
    codigo = totp_code(cfg.get("email_totp_secret", ""))
    if codigo and _fill(page, ["input[name='otc']", "#otcEntry"], codigo, 8000):
        LOG.info("desafio TOTP respondido")
        _click(page, ["button[type='submit']", "#idSubmit_SAOTCC_Button"])
        page.wait_for_timeout(5000)
    # "Ficar conectado?" → Não (variantes do fluxo novo e antigo)
    _click(page, ["#idBtn_Back", "button:has-text('Não')", "text=Não", "input[value='No']"], 6000)
    page.wait_for_timeout(2000)
    # se ainda estiver no post-login (post.srf), vai DIRETO para o inbox —
    # com a sessão estabelecida o outlook abre sem depender do redirect
    if "outlook.live.com" not in page.url:
        try:
            page.goto("https://outlook.live.com/mail/", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(4000)
        except Exception:  # noqa: BLE001
            pass
    return True


def _scan_ig(page):
    """Devolve a lista de e-mails do Instagram no inbox: [{label, code}] em ordem DOM."""
    return page.evaluate(
        "() => {"
        "  const out = [];"
        "  document.querySelectorAll('div[aria-label]').forEach(el => {"
        "    const a = el.getAttribute('aria-label') || '';"
        "    if (!a.toLowerCase().includes('instagram')) return;"
        "    const m = a.match(/(\\d{6})\\s+is your instagram/i);"
        "    if (m) out.push({label: a.slice(0, 80), code: m[1]});"
        "  });"
        "  return out;"
        "}"
    )


def esperar_codigo(page, timeout_min: float, reload_s: int = 10) -> str | None:
    """Garante estar no inbox (goto direto para /mail/) e espera um e-mail NOVO
    do Instagram (ignora códigos antigos de rodadas anteriores) até aparecer."""
    deadline = time.monotonic() + timeout_min * 60
    marcador_inicial = None
    primeiro = True
    while time.monotonic() < deadline:
        if "outlook.live.com" not in page.url:
            try:
                page.goto("https://outlook.live.com/mail/", wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(5000)
            except Exception:  # noqa: BLE001
                pass
        matches = _scan_ig(page)
        if primeiro:
            marcador_inicial = matches[0]["label"] if matches else None
            primeiro = False
            LOG.info("primeiro e-mail IG no inbox: %s", marcador_inicial or "(nenhum)")
        for m in matches:
            if marcador_inicial is None or m["label"] != marcador_inicial:
                return m["code"]
        try:
            page.reload(wait_until="domcontentloaded", timeout=30000)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(reload_s)
    return None


def ler_codigo_outlook(pw, cfg, out, timeout_min: float = 8) -> str | None:
    """Abre o Outlook num browser PRÓPRIO, SEM proxy (o provedor residencial
    bloqueia login.live.com), loga e devolve o código do IG (ou None).
    Recebe a instância playwright JÁ ABERTA — sync_playwright não pode ser
    aninhado dentro de outro `with sync_playwright()`."""
    browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
    ctx = browser.new_context(
        user_agent=UA_MS, viewport={"width": 412, "height": 915},
        locale="pt-BR", timezone_id="America/Sao_Paulo",
    )
    page = ctx.new_page()
    try:
        if not login_outlook(page, cfg):
            page.screenshot(path=str(out / "outlook_login_falhou.png"))
            return None
        try:
            page.wait_for_url("**outlook.live.com**", timeout=60000)
        except Exception:  # noqa: BLE001
            LOG.warning("não chegamos no outlook.live.com (url atual: %s)", page.url)
        page.wait_for_timeout(5000)
        page.screenshot(path=str(out / "outlook_inbox.png"))
        codigo = esperar_codigo(page, timeout_min)
        if codigo:
            LOG.info("código lido automaticamente do Outlook: %s", codigo)
        else:
            LOG.warning("código do Instagram não apareceu no Outlook a tempo")
        return codigo
    except Exception as exc:  # noqa: BLE001
        LOG.warning("leitura do Outlook falhou: %r", exc)
        try:
            page.screenshot(path=str(out / "outlook_erro.png"))
        except Exception:  # noqa: BLE001
            pass
        return None
    finally:
        browser.close()
