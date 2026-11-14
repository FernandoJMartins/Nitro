#!/usr/bin/env python3
"""Spike 6 — cadastro no fluxo DESKTOP (o que funcionou manualmente), Chrome real.

Receita do operador: navegador de PC (formulário único do /accounts/emailsignup/),
5sim Argentina, código por SMS. Chrome real + CDP + perfil persistente, SEM
emulação mobile.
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
    SmsClient,
    acao_segura,
    escolher_compra,
    perfil_e_sessao,
)

CHROME = "/usr/bin/google-chrome"
DEBUG_PORT = 9222

# perfil NOVO a cada execução: o perfil persistente acumulou cookies/histórico de
# dezenas de tentativas e o IG passou a dar rate limit no cadastro — tentativa
# limpa precisa de identidade de navegador limpa (igual ao teste manual que funcionou)
PROFILE = f"/root/chrome-perfil-fresco-{datetime.now().strftime('%H%M%S')}"

LOG = logging.getLogger("spike.browser_desktop")


class StepError(Exception):
    pass


def shot(page, out, nome):
    try:
        page.screenshot(path=str(out / f"{nome}.png"))
    except Exception:  # noqa: BLE001
        pass


def dump(page, out, nome):
    try:
        texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 800) : ''")
    except Exception:  # noqa: BLE001
        texto = ""
    (out / f"{nome}.txt").write_text(f"url: {page.url}\n\n{texto}", encoding="utf-8")


def preencher_nascimento(page, ano, mes_nome, dia):
    for alvo, valor in (("Select Month", mes_nome), ("Select Day", dia), ("Select Year", ano)):
        combo = page.locator(f"[aria-label='{alvo}']").first
        combo.wait_for(state="visible", timeout=8000)
        combo.click()
        page.wait_for_timeout(800)
        opt = page.locator("[role='option']").filter(has_text=re.compile(rf"^\s*{re.escape(valor)}\s*$")).first
        opt.wait_for(state="visible", timeout=6000)
        opt.click()
        page.wait_for_timeout(600)
        LOG.info("nascimento %s = %s", alvo, valor)


MESES = {1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June",
         7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"}


def tentativa(cfg, out) -> bool:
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
        proxy_cfg = cfg.get("proxy", "")
        if proxy_cfg:
            # ponte SOCKS5 local precisa estar viva (Chrome não autentica SOCKS5)
            try:
                requests.get("https://api.ipify.org?format=json",
                             proxies={"http": "http://127.0.0.1:8888", "https": "http://127.0.0.1:8888"},
                             timeout=20)
                LOG.info("ponte local ok — saída pelo proxy residencial")
            except Exception:  # noqa: BLE001
                subprocess.Popen(["python", "local_proxy.py"], cwd="/spike",
                                 stdout=open("/tmp/ponte.log", "a"), stderr=subprocess.STDOUT)
                time.sleep(2)
        else:
            LOG.info("SEM proxy — saída direta pelo IP da máquina")

        order = escolher_compra(sms, cfg)
        pid = f"{order['provider']}:{order['id']}"
        result["order"] = {"pid": pid, "phone": order["phone"], "provider": order["provider"]}
        LOG.info("número comprado: %s (pid %s)", order["phone"], pid)

        cc = COUNTRY_CC.get((order.get("country") or "").lower()) or cfg.get("phone_country_code", "")
        numero = re.sub(r"\D", "", order["phone"])
        if cc and numero.startswith(cc):
            numero = numero[len(cc):]
        telefone = f"+{cc}{numero}"
        LOG.info("telefone no formulário: %s (país %s)", telefone, order.get("country"))

        ano, mes, dia = cfg["birthday"].split("-")
        mes_nome = MESES[int(mes)]

        args = [
            CHROME,
            f"--remote-debugging-port={DEBUG_PORT}",
            f"--user-data-dir={PROFILE}",
        ]
        if cfg.get("proxy"):
            args.insert(2, "--proxy-server=http://127.0.0.1:8888")
        args += ["--no-sandbox", "--no-first-run", "--no-default-browser-check",
                 "--window-size=1200,900"]
        chrome = subprocess.Popen(args)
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
            ctx = browser.contexts[0]
            page = ctx.new_page()
            page.set_default_timeout(30000)

            page.goto("https://www.instagram.com/accounts/emailsignup/",
                      wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            shot(page, out, "01_formulario")
            dump(page, out, "01_formulario")
            if "/login" in page.url:
                raise StepError("redirecionado para /login — ambiente bloqueado")

            # formulário único do desktop (mesma receita do teste manual)
            page.get_by_label("Mobile number or email").fill(telefone)
            LOG.info("número preenchido")
            page.get_by_label("Password").fill(cfg["password"])
            LOG.info("senha preenchida")
            preencher_nascimento(page, ano, mes_nome, dia)
            page.get_by_label("Full name").fill(cfg["full_name"])
            LOG.info("nome preenchido")
            page.get_by_label("Username").fill(cfg["username"])
            LOG.info("username preenchido")
            shot(page, out, "02_preenchido")

            # Submit
            clicou = False
            for sel in ["button[type='submit']", "div[role='button']:has-text('Submit')"]:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=6000)
                    loc.click()
                    clicou = True
                    LOG.info("submit via %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            if not clicou:
                try:
                    page.get_by_text("Submit", exact=True).first.click()
                    clicou = True
                except Exception as exc:  # noqa: BLE001
                    raise StepError(f"sem botão Submit: {exc}")
            page.wait_for_timeout(6000)
            shot(page, out, "03_pos_submit")
            dump(page, out, "03_pos_submit")
            texto_submit = ""
            try:
                texto_submit = page.evaluate("() => document.body ? document.body.innerText.slice(0, 1500) : ''")
            except Exception:  # noqa: BLE001
                pass
            for marca in ("Please wait a few minutes", "wait a few minutes",
                          "try again", "restrict certain activity", "tente novamente"):
                if marca.lower() in texto_submit.lower():
                    raise StepError(f"IG respondeu com rate limit: '{marca}' — "
                                    "esperar o cooldown antes de tentar de novo (nenhum código foi enviado)")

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
                            LOG.info("menu de reenvio via %r", sel)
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
                            LOG.info("reenvio via %r", sel)
                            break
                        except Exception:  # noqa: BLE001
                            continue
            if not codigo:
                raise RuntimeError("código não chegou nem com reenvios")

            LOG.info("código recebido: %s", codigo)
            preencheu = False
            for sel in CODE_SELECTORS + ["input[type='text']"]:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=6000)
                    loc.fill(codigo)
                    preencheu = True
                    LOG.info("código preenchido em %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            if not preencheu:
                raise StepError("sem campo de código")
            for sel in ["button[type='submit']", "div[role='button']:has-text('Next')",
                        "div[role='button']:has-text('Submit')"]:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=6000)
                    loc.click()
                    LOG.info("envio do código via %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            page.wait_for_timeout(6000)
            shot(page, out, "04_pos_codigo")
            dump(page, out, "04_pos_codigo")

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
                result["notes"].append("sem cookie sessionid — ver 05_logado.png")
                raise StepError("sem sessionid após o cadastro")
            (out / "cookies.json").write_text(json.dumps(cookies, indent=2), encoding="utf-8")
            result["stages"].append("signup_desktop_ok")
            LOG.info("sessionid obtido (%d chars)", len(sessionid))
            browser.close()

        if not perfil_e_sessao(cfg, out, result):
            acao_segura(sms, pid, "cancel", result)
            return False
        acao_segura(sms, pid, "finish", result)
        result["ok"] = True
        result["notes"].append("conta criada, perfil configurado e sessão validada")
        return True
    except Exception as exc:  # noqa: BLE001
        LOG.exception("falhou")
        result["notes"].append(f"erro: {exc!r}")
        if pid:
            acao_segura(sms, pid, "cancel", result)
    finally:
        if chrome is not None:
            chrome.terminate()
        import shutil  # noqa: PLC0415
        shutil.rmtree(PROFILE, ignore_errors=True)  # perfil fresco é descartável
        result["terminado_em"] = datetime.now().isoformat()
        (out / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n===== RESUMO =====")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"saída em {out}")


def main() -> None:
    cfg = json.load(open("config.json"))
    out = Path(cfg.get("out_dir", "out")) / datetime.now().strftime("%Y%m%d-%H%M%S")
    tentativa(cfg, out)


if __name__ == "__main__":
    main()
