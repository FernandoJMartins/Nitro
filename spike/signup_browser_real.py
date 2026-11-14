#!/usr/bin/env python3
"""Spike 5 — cadastro no navegador REAL (Chrome de verdade via CDP, perfil persistente).

Diferença para os spikes anteriores: nada de Chromium do Playwright. Chrome
estável instalado no container, janela real (Xvfb), perfil persistente
(user-data-dir) e controle via CDP — o navegador fala como um Chrome comum
(TLS/HTTP2 reais), sem flags de automação no lançamento.

Fluxo: 5sim (favoritos <= teto) → signup/phone no Chrome real → código lido
do sms-receiver → nome/username/senha/nascimento → cookies → sessão via
instagrapi (bio/foto) → settings no formato do Nitro → validação.
"""
import json
import logging
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, ".")
from playwright.sync_api import sync_playwright  # noqa: E402

from run_spike import (  # noqa: E402
    CODE_SELECTORS,
    COUNTRY_CC,
    DISMISS_SELECTORS,
    FULL_NAME_SELECTORS,
    PASSWORD_SELECTORS,
    PHONE_SELECTORS,
    SUBMIT_SELECTORS,
    USERNAME_SELECTORS,
    UA_ANDROID,
    SmsClient,
    acao_segura,
    escolher_compra,
    perfil_e_sessao,
)

CHROME = "/usr/bin/google-chrome"
PROFILE = "/root/chrome-perfil"
DEBUG_PORT = 9222

LOG = logging.getLogger("spike.browser_real")


class StepError(Exception):
    pass


def fill_first(page, selectors, value, timeout_ms=15000):
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            loc.fill(value)
            LOG.info("preenchido %r", sel)
            return
        except Exception:  # noqa: BLE001
            continue
    raise StepError(f"nenhum campo em {selectors}")


def click_first(page, selectors, timeout_ms=15000):
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            try:
                loc.click()
            except Exception:  # noqa: BLE001
                loc.evaluate("el => el.click()")
            LOG.info("clicado %r", sel)
            return
        except Exception:  # noqa: BLE001
            continue
    raise StepError(f"nenhum botão em {selectors}")


def shot(page, out, nome):
    try:
        page.screenshot(path=str(out / f"{nome}.png"))
    except Exception:  # noqa: BLE001
        pass


def main() -> None:
    cfg = json.load(open("config.json"))
    out = Path(cfg.get("out_dir", "out")) / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(out / "spike.log", encoding="utf-8")],
    )
    LOG.info("saída em %s", out)
    result = {"ok": False, "stages": [], "notes": [], "iniciado_em": datetime.now().isoformat()}
    sms = SmsClient(cfg["sms_receiver_url"])
    pid = None
    chrome = None

    try:
        # ponte SOCKS5 local precisa estar viva (Chrome não autentica SOCKS5)
        try:
            requests.get("https://api.ipify.org?format=json",
                         proxies={"http": "http://127.0.0.1:8888", "https": "http://127.0.0.1:8888"},
                         timeout=20)
            LOG.info("ponte local ok")
        except Exception:  # noqa: BLE001
            subprocess.Popen(["python", "local_proxy.py"], cwd="/spike",
                             stdout=open("/tmp/ponte.log", "a"), stderr=subprocess.STDOUT)
            time.sleep(2)

        order = escolher_compra(sms, cfg)
        pid = f"{order['provider']}:{order['id']}"
        result["order"] = {"pid": pid, "phone": order["phone"], "provider": order["provider"]}
        LOG.info("número comprado: %s (pid %s)", order["phone"], pid)

        # DDI do PAÍS DO PEDIDO (o fallback troca de país — nunca confiar no config)
        cc = COUNTRY_CC.get((order.get("country") or "").lower()) or cfg.get("phone_country_code", "")
        numero = re.sub(r"\D", "", order["phone"])
        if cc and numero.startswith(cc):
            numero = numero[len(cc):]
        telefone = f"+{cc}{numero}"
        LOG.info("telefone no formulário: %s (país %s)", telefone, order.get("country"))

        chrome = subprocess.Popen([
            CHROME,
            f"--remote-debugging-port={DEBUG_PORT}",
            f"--user-data-dir={PROFILE}",
            "--proxy-server=http://127.0.0.1:8888",
            "--no-sandbox",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=430,930",
        ])
        for _ in range(40):
            try:
                requests.get(f"http://127.0.0.1:{DEBUG_PORT}/json/version", timeout=2)
                break
            except Exception:  # noqa: BLE001
                time.sleep(1)
        else:
            raise RuntimeError("chrome não subiu o debugger")

        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{DEBUG_PORT}")
            ctx = browser.contexts[0]  # perfil persistente do Chrome real
            page = ctx.new_page()
            page.set_default_timeout(30000)
            # emulação mobile via CDP (configuração normal de navegador, sem stealth):
            # o fluxo mobile é o mesmo que já mapeamos por completo nos spikes anteriores
            cdp = ctx.new_cdp_session(page)
            cdp.send("Emulation.setDeviceMetricsOverride",
                     {"width": 412, "height": 915, "deviceScaleFactor": 2, "mobile": True})
            cdp.send("Emulation.setUserAgentOverride", {"userAgent": UA_ANDROID})

            page.goto(cfg.get("instagram_url", "https://www.instagram.com/accounts/signup/phone/"),
                      wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(4000)
            shot(page, out, "01_aberto")
            if "/login" in page.url:
                raise StepError("redirecionado para /login — ambiente ainda bloqueado")

            fill_first(page, PHONE_SELECTORS, telefone)
            shot(page, out, "02_telefone_preenchido")
            click_first(page, SUBMIT_SELECTORS)
            page.wait_for_timeout(6000)
            shot(page, out, "03_pos_avancar")
            try:
                texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 600) : ''")
            except Exception:  # noqa: BLE001
                texto = ""
            (out / "03_pos_avancar.txt").write_text(f"url: {page.url}\n\n{texto}", encoding="utf-8")
            LOG.info("após Avançar — url: %s", page.url)

            # tela "Continuar" (o SMS só sai depois desse clique)
            for sel in ["div[role='button'][aria-label='Continuar']",
                        "div[role='button'][aria-label='Continue']",
                        "button:has-text('Continuar')",
                        "button:has-text('Continue')"]:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=12000)
                    loc.click()
                    LOG.info("continuar clicado via %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            else:
                LOG.info("tela de confirmação não apareceu — seguindo para o código")
            page.wait_for_timeout(2500)
            shot(page, out, "03b_codigo_pedido")
            try:
                texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 600) : ''")
            except Exception:  # noqa: BLE001
                texto = ""
            (out / "03b_antes_codigo.txt").write_text(f"url: {page.url}\n\n{texto}", encoding="utf-8")

            LOG.info("aguardando código do sms-receiver (5sim) — com reenvios na tela...")
            codigo = None
            for tentativa in range(4):
                try:
                    codigo = sms.wait_code(pid, 1.0)
                    break
                except TimeoutError:
                    for sel in ["text=Didn't get the code", "text=Não recebi o código"]:
                        try:
                            loc = page.locator(sel).first
                            loc.wait_for(state="visible", timeout=3000)
                            loc.click()
                            LOG.info("abriu menu de reenvio via %r", sel)
                            break
                        except Exception:  # noqa: BLE001
                            continue
                    page.wait_for_timeout(1500)
                    for sel in ["text=Resend confirmation code",
                                "text=Reenviar código de confirmação",
                                "text=Send again"]:
                        try:
                            loc = page.locator(sel).first
                            loc.wait_for(state="visible", timeout=3000)
                            loc.click()
                            LOG.info("reenvio confirmado via %r", sel)
                            break
                        except Exception:  # noqa: BLE001
                            continue
            if not codigo:
                raise RuntimeError("código não chegou nem com reenvios na tela")
            LOG.info("código recebido: %s", codigo)

            fill_first(page, CODE_SELECTORS, codigo)
            shot(page, out, "04_codigo_preenchido")
            click_first(page, SUBMIT_SELECTORS)
            page.wait_for_timeout(4000)

            fill_first(page, FULL_NAME_SELECTORS, cfg["full_name"])
            click_first(page, SUBMIT_SELECTORS)
            page.wait_for_timeout(3000)
            fill_first(page, USERNAME_SELECTORS, cfg["username"])
            click_first(page, SUBMIT_SELECTORS)
            page.wait_for_timeout(3000)
            fill_first(page, PASSWORD_SELECTORS, cfg["password"])
            click_first(page, SUBMIT_SELECTORS)
            page.wait_for_timeout(3000)

            ano, mes, dia = cfg["birthday"].split("-")
            for alvo, sel in (("mês", "select[title*='Month']"), ("dia", "select[title*='Day']"),
                              ("ano", "select[title*='Year']")):
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=4000)
                    loc.select_option(label=re.compile(rf"^\s*{dia if 'Day' in sel else mes if 'Month' in sel else ano}",
                                                       re.IGNORECASE))
                except Exception:  # noqa: BLE001
                    LOG.info("nascimento %s via select não achado — seguindo", alvo)
            click_first(page, SUBMIT_SELECTORS)
            page.wait_for_timeout(5000)

            for i in range(4):
                for sel in DISMISS_SELECTORS:
                    try:
                        loc = page.locator(sel).first
                        loc.wait_for(state="visible", timeout=2500)
                        loc.click()
                        break
                    except Exception:  # noqa: BLE001
                        continue
            shot(page, out, "05_logado")
            cookies = ctx.cookies()
            sessionid = next((c["value"] for c in cookies if c["name"] == "sessionid"), None)
            if not sessionid:
                result["notes"].append("sem cookie sessionid — ver print 05_logado.png")
                raise StepError("sem sessionid após o cadastro")
            (out / "cookies.json").write_text(json.dumps(cookies, indent=2), encoding="utf-8")
            result["stages"].append("signup_browser_real_ok")
            LOG.info("sessionid obtido (%d chars)", len(sessionid))
            browser.close()

        if not perfil_e_sessao(cfg, out, result):
            acao_segura(sms, pid, "cancel", result)
            return
        acao_segura(sms, pid, "finish", result)
        result["ok"] = True
        result["notes"].append("conta criada, perfil configurado e sessão validada")
    except Exception as exc:  # noqa: BLE001
        LOG.exception("falhou")
        result["notes"].append(f"erro: {exc!r}")
        if pid:
            acao_segura(sms, pid, "cancel", result)
    finally:
        if chrome is not None:
            chrome.terminate()
        result["terminado_em"] = datetime.now().isoformat()
        (out / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n===== RESUMO =====")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"saída em {out}")


if __name__ == "__main__":
    main()
