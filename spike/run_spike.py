#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Spike — criar 1 conta no Instagram só com SMS e validar a sessão no formato do Nitro.

Fluxo (1 conta por execução):
  1. Conecta no sms-receiver e compra um número virtual (produto `instagram`).
  2. Abre o Chromium (fluxo web mobile) e tenta o cadastro com o número.
     - Cada etapa tem seletores "melhor esforço"; se nada casar, o script tira
       print, despeja o texto da tela e espera o OPERADOR terminar a etapa
       manualmente no navegador (ENTER para continuar). Captcha, se aparecer, é
       resolvido por você — o script nunca tenta burlá-lo.
  3. Extrai os cookies (sessionid) e os salva em `cookies.json`.
  4. Usa o MESMO fork instagrapi do Nitro para: `login_by_sessionid` →
      definir bio (`account_set_biography`) → trocar foto
      (`account_change_picture`) → serializar `get_settings()` no formato
      exato do `session_data` do Nitro.
  5. Valida a sessão reidratando o blob num Client novo (user_info) e encerra
      o pedido de SMS com `finish` (falha → `cancel`/`ban`).

Uso:
  python run_spike.py --mode check          # só testa sms-receiver + browser
  python run_spike.py                       # spike completo
  python run_spike.py --config caminho.json

Tudo o que acontece fica em out/<timestamp>/ (log, prints, cookies, settings,
result.json) — é essa pasta que você cola de volta na conversa.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import requests

LOG = logging.getLogger("spike")

# seletores do fluxo ATUAL do Instagram (signup/phone → code → name → username → password → birthday)
PHONE_SELECTORS = [
    "input[type='tel']",
    "input[aria-label='Número do celular']",
    "input[aria-label='Phone number']",
    "input[name='emailOrPhone']",
]
FULL_NAME_SELECTORS = [
    "input[aria-label='Nome completo']",
    "input[aria-label='Full name']",
    "input[name='fullName']",
]
USERNAME_SELECTORS = [
    "input[aria-label='Nome de usuário']",
    "input[aria-label='Username']",
    "input[name='username']",
]
PASSWORD_SELECTORS = [
    "input[aria-label='Senha']",
    "input[aria-label='Password']",
    "input[name='password']",
]
CODE_SELECTORS = [
    "input[aria-label='Código de confirmação']",
    "input[aria-label='Confirmation code']",
    "input[name='email_confirmation_code']",
    "input[inputmode='numeric']",
]
SUBMIT_SELECTORS = [
    "button[type='submit']",
    # o fluxo novo usa div[role=button] (bloks), não <button>
    "div[role='button'][aria-label='Avançar']",
    "div[role='button'][aria-label='Next']",
    "div[role='button'][aria-label='Continuar']",
    "div[role='button'][aria-label='Continue']",
    "div[role='button'][aria-label='Confirmar']",
    "div[role='button'][aria-label='Confirm']",
    "button:has-text('Next')",
    "button:has-text('Avançar')",
    "button:has-text('Continuar')",
    "button:has-text('Continue')",
    "button:has-text('Confirm')",
    "button:has-text('Confirmar')",
]
# telas pós-criação que dá para dispensar ("Agora não")
DISMISS_SELECTORS = [
    "button:has-text('Not Now')",
    "button:has-text('Agora não')",
    "button:has-text('Skip')",
    "button:has-text('Pular')",
]
# reenvio do código ("Não recebi o código" → botão de reenviar)
RESEND_LINKS = [
    "text=Não recebi o código",
    "text=Didn't get the code",
    "text=Send again",
    "text=Resend",
]
RESEND_CONFIRM = [
    "text=Reenviar código de confirmação",
    "text=Resend confirmation code",
    "text=Reenviar SMS",
    "text=Enviar SMS novamente",
    "text=Send SMS again",
    "text=Try again",
]
# troca para confirmação por e-mail (o próprio IG oferece na tela do código)
EMAIL_LINK_SELECTORS = [
    "text=Confirmar por email",
    "text=Confirm by email",
]
EMAIL_SELECTORS = [
    "input[type='email']",
    "input[aria-label='E-mail']",
    "input[aria-label='Email']",
    "input[aria-label='Endereço de e-mail']",
    "input[name='email']",
]

UA_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
USERNAME_BAD = re.compile(r"^[._]|[._]$|\.\.|__|\._|_\.")

# código telefônico por país — os provedores devolvem o país pelo nome (5sim) ou id
COUNTRY_CC = {
    "argentina": "54", "brazil": "55", "canada": "1", "england": "44",
    "indonesia": "62", "latvia": "371", "lithuania": "370", "russia": "7",
    "usa": "1",
}


class StepError(Exception):
    """Etapa não resolvida pelos seletores — aciona o modo humano."""


# ---------------------------------------------------------------- utilidades
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_config(path: str) -> dict:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    obrigatorios = [
        "sms_receiver_url", "full_name", "username", "password",
        "birthday", "bio", "profile_pic",
    ]
    faltando = [k for k in obrigatorios if not cfg.get(k)]
    if faltando:
        sys.exit(f"config.json sem os campos: {', '.join(faltando)}")
    if not USERNAME_RE.match(cfg["username"]) or USERNAME_BAD.search(cfg["username"]):
        LOG.warning("username '%s' pode ser recusado pelo Instagram (mesma validação do Nitro)", cfg["username"])
    return cfg


def proxy_dict(proxy_url: str) -> dict | None:
    """URL 'socks5://user:senha@host:porta' -> dict do Playwright. Vazio = conexão direta."""
    if not proxy_url:
        return None
    p = urllib.parse.urlsplit(proxy_url)
    d = {"server": f"{p.scheme}://{p.hostname}:{p.port}"}
    if p.username:
        d["username"] = urllib.parse.unquote(p.username)
        d["password"] = urllib.parse.unquote(p.password or "")
    return d


def split_phone(phone: str, cc: str) -> tuple[str, str]:
    """Normaliza o número do provedor -> (codigo_pais, numero_local).

    Tolera '+55119...', '55119...' e número local puro. Em dúvida, o modo
    humano corrige no navegador — não é ponto de falha do spike.
    """
    digits = re.sub(r"\D", "", phone)
    cc_digits = cc.lstrip("+")
    if cc_digits and digits.startswith(cc_digits):
        return cc_digits, digits[len(cc_digits):]
    if phone.startswith("+"):
        return digits[:2], digits[2:]
    return cc_digits, digits


# ---------------------------------------------------------------- sms-receiver
class SmsClient:
    def __init__(self, base_url: str, timeout: int = 20):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, params: dict | None = None):
        r = requests.get(f"{self.base}{path}", params=params, timeout=self.timeout)
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        return r.json()

    def _post(self, path: str, payload: dict | None = None):
        r = requests.post(f"{self.base}{path}", json=payload or {}, timeout=self.timeout)
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        return r.json()

    def health(self) -> dict:
        return self._get("/health")

    def providers(self) -> list:
        return self._get("/api/vn/providers")

    def prices(self, product: str = "instagram") -> tuple[list, dict]:
        data = self._get("/api/vn/prices", params={"product": product})
        return data.get("rows", []), data.get("errors", {})

    def favs(self) -> list:
        """Favoritos salvos no painel do sms-receiver ('provedor|país|operadora')."""
        return self._get("/api/vn/favs")

    def orders(self) -> list:
        return self._get("/api/vn/orders")

    def buy(self, provider: str, country: str, operator: str) -> dict:
        return self._post("/api/vn/buy", {
            "provider": provider, "product": "instagram",
            "country": country, "operator": operator,
        })

    def act(self, pid: str, action: str) -> dict:
        return self._post(f"/api/vn/orders/{urllib.parse.quote(pid, safe='')}/{action}")

    def wait_code(self, pid: str, timeout_min: int, poll_s: int = 5) -> str:
        """Polla os pedidos até o código chegar. O sms-receiver já extrai o
        código do provedor (campo sms[].code) — aqui só esperamos."""
        deadline = time.monotonic() + timeout_min * 60
        while time.monotonic() < deadline:
            for o in self.orders():
                if f"{o['provider']}:{o['id']}" != pid:
                    continue
                if o.get("status") in ("CANCELED", "TIMEOUT", "BANNED", "FINISHED"):
                    raise RuntimeError(f"pedido encerrou sem código (status {o['status']})")
                for sms in o.get("sms") or []:
                    if sms.get("code"):
                        return sms["code"]
            time.sleep(poll_s)
        raise TimeoutError(f"código não chegou em {timeout_min} min")


# ---------------------------------------------------------------- navegador
def dump_state(page, out: Path, name: str) -> None:
    try:
        page.screenshot(path=str(out / f"{name}.png"), full_page=True)
    except Exception as exc:  # noqa: BLE001
        LOG.warning("print falhou: %s", exc)
    try:
        texto = page.evaluate("() => document.body ? document.body.innerText.slice(0, 3000) : ''")
    except Exception:  # noqa: BLE001
        texto = ""
    (out / f"{name}.txt").write_text(f"url: {page.url}\n\n{texto}", encoding="utf-8")


def run_step(page, out: Path, name: str, fn) -> None:
    """Executa uma etapa; se ela falhar nos seletores, entra em modo humano."""
    try:
        fn()
        page.screenshot(path=str(out / f"{name}_ok.png"))
        LOG.info("[ok] %s", name)
    except StepError as exc:
        LOG.warning("[falha-auto] %s: %s", name, exc)
        dump_state(page, out, name)
        if not sys.stdin.isatty():
            # sem operador na frente do terminal (execução automatizada): aborta
            # limpo, deixando os prints para análise — nunca trava esperando input.
            raise StepError(f"modo humano indisponível (stdin não interativo) — veja {name}.* em out/")
        print(f"\n>>> HUMANO: complete a etapa '{name}' direto no navegador e tecle ENTER aqui. <<<")
        input()
        page.screenshot(path=str(out / f"{name}_apos_humano.png"))
        LOG.info("[humano] %s continuada", name)


def fill_first(page, selectors: list[str], value: str, timeout_ms: int = 15000) -> None:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            loc.fill(value)
            LOG.info("preenchido %r com %r", sel, value)
            return
        except Exception:  # noqa: BLE001
            continue
    raise StepError(f"nenhum campo encontrado em {selectors}")


def click_first(page, selectors: list[str], timeout_ms: int = 15000) -> None:
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            try:
                loc.click()
            except Exception:  # noqa: BLE001 — bloks: elemento pode não aceitar clique de mouse
                loc.evaluate("el => el.click()")
            LOG.info("clicado %r", sel)
            return
        except Exception:  # noqa: BLE001
            continue
    raise StepError(f"nenhum botão encontrado em {selectors}")


def try_dismiss(page, out: Path, name: str) -> None:
    """Tenta dispensar telas pós-criação (salvar login, sincronizar contatos...)."""
    for sel in DISMISS_SELECTORS:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=2500)
            loc.click()
            page.screenshot(path=str(out / f"{name}.png"))
            LOG.info("dispensado %r", sel)
            return
        except Exception:  # noqa: BLE001
            continue
    LOG.info("[sem dispensa] %s não apareceu", name)


def signup_flow(cfg: dict, order: dict, sms: SmsClient, out: Path, result: dict) -> bool:
    """Navegador: cadastro com o número comprado. Devolve True se criou a conta."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415 — import pesado só aqui

    cc_pais = COUNTRY_CC.get((order.get("country") or "").lower())
    cc = cc_pais or cfg.get("phone_country_code", "")
    cc, numero = split_phone(order["phone"], cc)
    if not numero:
        numero = re.sub(r"\D", "", order["phone"])
    pid = f"{order['provider']}:{order['id']}"
    LOG.info("número comprado: +%s %s (pid %s, %s)", cc, numero, pid, order["provider"])

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=cfg.get("headless", False),
            proxy=proxy_dict(cfg.get("proxy", "")),
            args=["--no-sandbox"],
        )
        ctx = browser.new_context(
            user_agent=UA_ANDROID,
            viewport={"width": 412, "height": 915},
            locale=cfg.get("locale", "pt-BR"),
            timezone_id=cfg.get("timezone", "America/Sao_Paulo"),
        )
        page = ctx.new_page()
        page.set_default_timeout(30000)

        def abrir_cadastro():
            page.goto(cfg.get("instagram_url", "https://www.instagram.com/accounts/signup/phone/"),
                      wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)

        def preencher_telefone():
            # fluxo atual: UM campo de telefone, sem seletor de país — preenche
            # o número internacional completo (+CC + número)
            if "/login" in page.url:
                raise StepError("redirecionado para /login — cadastro bloqueado para este IP/ambiente agora")
            try:
                fill_first(page, PHONE_SELECTORS, f"+{cc}{numero}")
            except StepError:
                # página pode ter vindo em branco (proxy) — recarrega uma vez
                LOG.warning("campo de telefone ausente — recarregando a página uma vez")
                page.reload(wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(5000)
                if "/login" in page.url:
                    raise StepError("redirecionado para /login após reload — cadastro bloqueado agora")
                fill_first(page, PHONE_SELECTORS, f"+{cc}{numero}")
            click_first(page, SUBMIT_SELECTORS)

        def preencher_nome():
            fill_first(page, FULL_NAME_SELECTORS, cfg["full_name"])
            click_first(page, SUBMIT_SELECTORS)

        def preencher_username():
            fill_first(page, USERNAME_SELECTORS, cfg["username"])
            click_first(page, SUBMIT_SELECTORS)

        def preencher_senha():
            fill_first(page, PASSWORD_SELECTORS, cfg["password"])
            click_first(page, SUBMIT_SELECTORS)

        def preencher_nascimento():
            ano, mes, dia = cfg["birthday"].split("-")
            for alvo, sel in (("mês", "select[title*='Month']"), ("dia", "select[title*='Day']"),
                              ("ano", "select[title*='Year']")):
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=4000)
                    loc.select_option(label=re.compile(rf"^\s*{dia if 'Day' in sel else mes if 'Month' in sel else ano}",
                                                       re.IGNORECASE))
                    LOG.info("nascimento: %s ok", alvo)
                except Exception as exc:  # noqa: BLE001
                    LOG.info("nascimento %s via select falhou (%s) — seguindo", alvo, exc)
            click_first(page, SUBMIT_SELECTORS)

        def confirmar_envio():
            # tela intermediária "Enviaremos um código para +XX ... Continuar":
            # o SMS SÓ sai depois deste clique. Sem ela, o fluxo seguiu direto.
            for sel in ["div[role='button'][aria-label='Continuar']",
                        "div[role='button'][aria-label='Continue']",
                        "button:has-text('Continuar')",
                        "button:has-text('Continue')"]:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=12000)
                    try:
                        loc.click()
                    except Exception:  # noqa: BLE001
                        loc.evaluate("el => el.click()")
                    LOG.info("envio do SMS confirmado via %r", sel)
                    return
                except Exception:  # noqa: BLE001
                    continue
            LOG.info("tela de confirmação não apareceu — fluxo seguiu direto para o código")

        def clicar_reenvio_sms():
            clicou = False
            for sel in RESEND_LINKS:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=3000)
                    loc.click()
                    clicou = True
                    LOG.info("clicado reenvio: %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            if clicou:
                page.wait_for_timeout(1500)
                for sel in RESEND_CONFIRM:
                    try:
                        loc = page.locator(sel).first
                        loc.wait_for(state="visible", timeout=3000)
                        try:
                            loc.click()
                        except Exception:  # noqa: BLE001
                            loc.evaluate("el => el.click()")
                        LOG.info("reenvio confirmado: %r", sel)
                        break
                    except Exception:  # noqa: BLE001
                        continue
            else:
                LOG.warning("link de reenvio não encontrado — esperando próxima janela")

        def codigo_por_email() -> str | None:
            """Abre o menu 'Não recebi o código' → 'Confirmar por email' → preenche o
            e-mail → espera o operador escrever o código em codigo_email.txt."""
            # 1) abre o menu de opções
            for sel in RESEND_LINKS:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=4000)
                    loc.click()
                    LOG.info("menu aberto via %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            page.wait_for_timeout(2000)
            # 2) escolhe "Confirmar por email" dentro do menu
            for sel in EMAIL_LINK_SELECTORS:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=4000)
                    loc.click()
                    LOG.info("clicado: %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            # 3) preenche o e-mail e avança
            page.wait_for_timeout(2500)
            fill_first(page, EMAIL_SELECTORS, cfg["email"])
            click_first(page, SUBMIT_SELECTORS)
            page.screenshot(path=str(out / "05_email_solicitado.png"))
            LOG.info("código solicitado por e-mail para %s", cfg["email"])
            arquivo = Path(cfg.get("codigo_email_arquivo", "codigo_email.txt"))
            if arquivo.exists():
                arquivo.unlink()
            LOG.info(">>> ESCREVA o código de 6 dígitos em '%s' (espera até %s min) <<<",
                     arquivo, cfg.get("email_timeout_min", 12))
            deadline = time.monotonic() + float(cfg.get("email_timeout_min", 12)) * 60
            while time.monotonic() < deadline:
                if arquivo.exists():
                    try:
                        digitos = re.sub(r"\D", "", arquivo.read_text(encoding="utf-8"))
                    except Exception:  # noqa: BLE001
                        digitos = ""
                    if re.fullmatch(r"\d{6}", digitos):
                        arquivo.unlink(missing_ok=True)
                        return digitos
                time.sleep(5)
            return None

        def preencher_codigo():
            # salva o HTML da página do código para mapearmos o markup do reenvio
            try:
                html = page.evaluate("() => document.body ? document.body.innerHTML.slice(0, 20000) : ''")
                (out / "codigo_page.html").write_text(html, encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            codigo = None
            # fase 1: SMS — 2 janelas com reenvio (~2,5 min)
            for _ in range(2):
                try:
                    codigo = sms.wait_code(pid, 1.0)
                    break
                except TimeoutError:
                    clicar_reenvio_sms()
            # fase 2: e-mail (o próprio IG oferece quando o SMS falha)
            if not codigo and cfg.get("email"):
                LOG.info("SMS sem resposta — trocando para confirmação por e-mail")
                codigo = codigo_por_email()
            if not codigo:
                raise StepError("código não chegou nem por SMS nem por e-mail")
            LOG.info("código recebido: %s", codigo)
            try:
                page.wait_for_url("**/code/**", timeout=5000)
            except Exception:  # noqa: BLE001 — pode renderizar o campo sem trocar de URL
                LOG.info("url atual: %s", page.url)
            fill_first(page, CODE_SELECTORS, codigo)
            click_first(page, SUBMIT_SELECTORS)

        try:
            run_step(page, out, "01_cadastro_aberto", abrir_cadastro)
            run_step(page, out, "02_telefone", preencher_telefone)
            run_step(page, out, "03_confirmar_envio", confirmar_envio)
            run_step(page, out, "04_codigo_sms", preencher_codigo)
            run_step(page, out, "05_nome", preencher_nome)
            run_step(page, out, "06_username", preencher_username)
            run_step(page, out, "07_senha", preencher_senha)
            run_step(page, out, "08_nascimento", preencher_nascimento)
        except Exception as exc:  # noqa: BLE001
            LOG.exception("signup abortou na etapa automática")
            dump_state(page, out, "08_erro_fatal")
            result["notes"].append(f"signup abortou: {exc!r} — veja 08_erro_fatal.*")
            result["notes"].append("Se a tela pediu E-MAIL obrigatório, anote: isso é o critério de abandono do spike.")
            return False

        # pós-criação: dispensar telas extras (salvar login, contatos, e-mail)
        for i in range(4):
            try_dismiss(page, out, f"09_pos_criacao_{i}")

        page.screenshot(path=str(out / "10_logado.png"))
        cookies = ctx.cookies()
        sessionid = next((c["value"] for c in cookies if c["name"] == "sessionid"), None)
        if not sessionid:
            dump_state(page, out, "10_sem_sessionid")
            result["notes"].append("não achei cookie sessionid após o cadastro — ver print 10_sem_sessionid.*")
            return False
        (out / "cookies.json").write_text(json.dumps(cookies, indent=2), encoding="utf-8")
        result["stages"].append("signup_ok")
        result["sessionid_tem_digitos"] = len(sessionid)
        result["username_tentado"] = cfg["username"]
        LOG.info("conta criada? sessionid com %d chars salvo em cookies.json", len(sessionid))
        browser.close()
        return True


def signup_flow_email(cfg: dict, out: Path, result: dict) -> bool:
    """Cadastro POR E-MAIL (o caminho 'Cadastrar-se com o email' do IG).

    Sem SMS: e-mail → nome → username → senha → nascimento → código no e-mail
    (operador escreve em codigo_email.txt). Devolve True se criou a conta."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=cfg.get("headless", False),
            proxy=proxy_dict(cfg.get("proxy", "")),
            args=["--no-sandbox"],
        )
        ctx = browser.new_context(
            user_agent=UA_ANDROID,
            viewport={"width": 412, "height": 915},
            locale=cfg.get("locale", "pt-BR"),
            timezone_id=cfg.get("timezone", "America/Sao_Paulo"),
        )
        page = ctx.new_page()
        page.set_default_timeout(30000)

        def abrir_cadastro():
            page.goto(cfg.get("instagram_email_url", "https://www.instagram.com/accounts/signup/email/"),
                      wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3500)
            if "/login" in page.url:
                raise StepError("redirecionado para /login — cadastro bloqueado para este IP/ambiente agora")

        def preencher_email():
            try:
                fill_first(page, EMAIL_SELECTORS, cfg["email"])
            except StepError:
                LOG.warning("campo de e-mail ausente — recarregando a página uma vez")
                page.reload(wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(5000)
                fill_first(page, EMAIL_SELECTORS, cfg["email"])
            click_first(page, SUBMIT_SELECTORS)

        def preencher_nome():
            fill_first(page, FULL_NAME_SELECTORS, cfg["full_name"])
            click_first(page, SUBMIT_SELECTORS)

        def preencher_username():
            fill_first(page, USERNAME_SELECTORS, cfg["username"])
            click_first(page, SUBMIT_SELECTORS)

        def preencher_senha():
            fill_first(page, PASSWORD_SELECTORS, cfg["password"])
            click_first(page, SUBMIT_SELECTORS)

        def preencher_nascimento():
            ano, mes, dia = cfg["birthday"].split("-")
            for alvo, sel in (("mês", "select[title*='Month']"), ("dia", "select[title*='Day']"),
                              ("ano", "select[title*='Year']")):
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=4000)
                    loc.select_option(label=re.compile(rf"^\s*{dia if 'Day' in sel else mes if 'Month' in sel else ano}",
                                                       re.IGNORECASE))
                    LOG.info("nascimento: %s ok", alvo)
                except Exception as exc:  # noqa: BLE001
                    LOG.info("nascimento %s via select falhou (%s) — seguindo", alvo, exc)
            click_first(page, SUBMIT_SELECTORS)

        def preencher_codigo_email():
            page.screenshot(path=str(out / "06_email_codigo_pedido.png"))
            LOG.info("código solicitado por e-mail para %s", cfg["email"])
            codigo = None
            if cfg.get("email_dropinbox"):
                LOG.info("lendo o código da caixa própria (drop inbox)...")
                try:
                    from drop_inbox import ler_codigo as ler_drop  # noqa: PLC0415
                    codigo = ler_drop(cfg["email"], float(cfg.get("email_timeout_min", 8)))
                except Exception as exc:  # noqa: BLE001
                    LOG.warning("leitor do drop inbox quebrou: %r — caindo no manual", exc)
            elif cfg.get("email_password"):
                LOG.info("lendo o código automaticamente do Outlook...")
                try:
                    from outlook_reader import ler_codigo_outlook  # noqa: PLC0415
                    codigo = ler_codigo_outlook(p, cfg, out, float(cfg.get("email_timeout_min", 8)))
                except Exception as exc:  # noqa: BLE001
                    LOG.warning("leitor do Outlook quebrou: %r — caindo no manual", exc)
            if not codigo:
                LOG.info("fallback manual: código em '%s' (espera até %s min)",
                         cfg.get("codigo_email_arquivo", "codigo_email.txt"), cfg.get("email_timeout_min", 12))
                arquivo = Path(cfg.get("codigo_email_arquivo", "codigo_email.txt"))
                if arquivo.exists():
                    arquivo.unlink()
                deadline = time.monotonic() + float(cfg.get("email_timeout_min", 12)) * 60
                while time.monotonic() < deadline:
                    if arquivo.exists():
                        try:
                            digitos = re.sub(r"\D", "", arquivo.read_text(encoding="utf-8"))
                        except Exception:  # noqa: BLE001
                            digitos = ""
                        if re.fullmatch(r"\d{6}", digitos):
                            arquivo.unlink(missing_ok=True)
                            codigo = digitos
                            break
                    time.sleep(5)
            if not codigo:
                raise StepError("código de e-mail não chegou nem automático nem manual")
            LOG.info("código recebido: %s", codigo)
            fill_first(page, CODE_SELECTORS, codigo)
            click_first(page, SUBMIT_SELECTORS)

        try:
            run_step(page, out, "01_cadastro_email", abrir_cadastro)
            run_step(page, out, "02_email", preencher_email)
            run_step(page, out, "03_codigo_email", preencher_codigo_email)
            run_step(page, out, "04_nome", preencher_nome)
            run_step(page, out, "05_username", preencher_username)
            run_step(page, out, "06_senha", preencher_senha)
            run_step(page, out, "07_nascimento", preencher_nascimento)
        except Exception as exc:  # noqa: BLE001
            LOG.exception("signup por e-mail abortou")
            dump_state(page, out, "08_erro_fatal")
            result["notes"].append(f"signup por e-mail abortou: {exc!r} — veja 08_erro_fatal.*")
            browser.close()
            return False

        for i in range(4):
            try_dismiss(page, out, f"09_pos_criacao_{i}")

        page.screenshot(path=str(out / "10_logado.png"))
        cookies = ctx.cookies()
        sessionid = next((c["value"] for c in cookies if c["name"] == "sessionid"), None)
        if not sessionid:
            dump_state(page, out, "10_sem_sessionid")
            result["notes"].append("não achei cookie sessionid após o cadastro — ver print 10_sem_sessionid.*")
            browser.close()
            return False
        (out / "cookies.json").write_text(json.dumps(cookies, indent=2), encoding="utf-8")
        result["stages"].append("signup_email_ok")
        result["sessionid_tem_digitos"] = len(sessionid)
        result["username_tentado"] = cfg["username"]
        LOG.info("conta criada via e-mail? sessionid com %d chars salvo", len(sessionid))
        browser.close()
        return True


# ---------------------------------------------------------------- instagrapi (mesmo fork do Nitro)
def perfil_e_sessao(cfg: dict, out: Path, result: dict) -> bool:
    """login_by_sessionid + bio + foto + settings no formato do Nitro + validação."""
    from instagrapi import Client  # noqa: PLC0415

    cookies = json.loads((out / "cookies.json").read_text(encoding="utf-8"))
    sessionid = next(c["value"] for c in cookies if c["name"] == "sessionid")
    proxy_url = cfg.get("proxy") or None

    cl = Client(proxy=proxy_url)
    cl.login_by_sessionid(sessionid)
    info = cl.user_info(cl.user_id)
    LOG.info("fork logado como @%s (id %s)", info.username, info.user_id)
    result["stages"].append("fork_login_by_sessionid_ok")

    if cfg.get("bio") and hasattr(cl, "account_set_biography"):
        cl.account_set_biography(cfg["bio"])
        LOG.info("bio definida")
        result["stages"].append("bio_ok")
    else:
        result["notes"].append("account_set_biography indisponível — bio não definida")

    foto = Path(cfg["profile_pic"])
    if foto.exists() and hasattr(cl, "account_change_picture"):
        cl.account_change_picture(foto)
        LOG.info("foto de perfil trocada")
        result["stages"].append("foto_ok")
    elif not foto.exists():
        result["notes"].append(f"foto {foto} não existe — etapa pulada")
    else:
        result["notes"].append("account_change_picture indisponível — foto não trocada")

    settings_blob = json.dumps(cl.get_settings())
    (out / "session_settings.json").write_text(settings_blob, encoding="utf-8")
    LOG.info("settings serializados (%d bytes) — mesmo formato do session_data do Nitro", len(settings_blob))

    # validação: reidratar o blob num Client NOVO (é o que o Nitro faz no check_session)
    cl2 = Client(proxy=proxy_url)
    cl2.set_settings(json.loads(settings_blob))
    cl2.user_info(cl2.user_id)
    LOG.info("sessão reidratada e validada")
    result["stages"].append("sessao_validada")
    return True


# ---------------------------------------------------------------- orquestração
def escolher_compra(sms: SmsClient, cfg: dict) -> dict:
    """Compra no provedor/país/operadora ESCOLHIDOS no config — nunca automático.

    Antes de comprar, confirma o preço da combinação na lista de ofertas e
    aborta se passar do teto (`max_custo`, padrão 0.1). Se a combinação
    escolhida não tiver número disponível, tenta os DEMAIS FAVORITOS do mesmo
    provedor dentro do teto (ordenados por taxa de sucesso, pulando taxa 0) —
    o pool de escolha continua sendo só os favoritos do operador."""
    provider = (cfg.get("provider") or "").strip()
    country = (cfg.get("country") or "").strip()
    operator = (cfg.get("operator") or "any").strip()
    max_custo = float(cfg.get("max_custo", 0.1))
    if not provider:
        sys.exit("config.json: informe o `provider` que você quer usar (não existe modo automático).")
    if not country:
        sys.exit("config.json: informe o `country` escolhido (qualquer país, ex.: 'usa').")

    rows, errors = sms.prices("instagram")
    chave = f"{provider}|{country}|{operator}"
    por_chave = {f"{x['provider']}|{x['country']}|{x['operator']}": x for x in rows}

    # candidatas: a configurada primeiro, depois os demais favoritos do MESMO
    # provedor dentro do teto, ordenados por taxa de sucesso (maior primeiro).
    candidatas = [chave]
    for f in sms.favs():
        if f == chave or f.split("|")[0] != provider:
            continue
        r = por_chave.get(f)
        if r is None or (r["cost"] or 0) > max_custo:
            continue
        taxa = r.get("rate")
        if taxa is not None and taxa <= 0:
            LOG.info("pulando favorito %s: taxa de sucesso 0", f)
            continue
        candidatas.append(f)
    candidatas = candidatas[:1] + sorted(candidatas[1:], key=lambda k: -(por_chave.get(k, {}).get("rate") or 0))

    tentadas = []
    for k in candidatas:
        pv, cc2, op = k.split("|")
        r = por_chave.get(k)
        if r is None:
            LOG.warning("combinação %s não está na lista de preços agora — pulando", k)
            tentadas.append((k, "sem preço confirmado"))
            continue
        custo = r["cost"] or 0
        if custo > max_custo:
            LOG.info("pulando %s: custo %s acima do teto %s", k, custo, max_custo)
            tentadas.append((k, f"custo {custo} acima do teto"))
            continue
        LOG.info("tentando %s → custo %s (teto %s), taxa %s, estoque %d",
                 k, custo, max_custo, r.get("rate"), r.get("count"))
        try:
            return sms.buy(pv, cc2, op)
        except RuntimeError as exc:
            LOG.warning("compra falhou em %s: %s", k, exc)
            tentadas.append((k, str(exc)))
            continue
    sys.exit("nenhuma combinação dos favoritos tem número agora → " +
             "; ".join(f"{k}: {e}" for k, e in tentadas))


def acao_segura(sms: SmsClient, pid: str, acao: str, result: dict) -> None:
    """finish/cancel/ban sem derrubar o fluxo: pedido já morto no provedor
    (ex.: 'order not found') é registrado como nota, não como erro fatal."""
    try:
        sms.act(pid, acao)
        result["notes"].append(f"pedido SMS {acao}: ok")
    except Exception as exc:  # noqa: BLE001
        result["notes"].append(f"pedido SMS {acao} falhou (não fatal): {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Spike — conta no Instagram só com SMS.")
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--mode", choices=["full", "check"], default="full")
    args = parser.parse_args()

    cfg = load_config(args.config)
    out = Path(cfg.get("out_dir", "out")) / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(out / "spike.log", encoding="utf-8")],
    )
    LOG.info("saída em %s", out)
    result: dict = {"ok": False, "stages": [], "notes": [], "iniciado_em": now_iso()}

    sms = SmsClient(cfg["sms_receiver_url"])
    try:
        LOG.info("health: %s", sms.health())
        provedores = sms.providers()
        LOG.info("provedores: %s", [(p["name"], p.get("balance", p.get("error"))) for p in provedores])
        rows, errors = sms.prices("instagram")
        LOG.info("ofertas de instagram: %d (erros: %s)", len(rows), errors or "nenhum")
        max_custo = float(cfg.get("max_custo", 0.1))
        favs = sms.favs()
        LOG.info("favoritos (%d): %s", len(favs), ", ".join(favs) if favs else "nenhum")
        dentro = []
        for f in favs:
            r = next((x for x in rows if f"{x['provider']}|{x['country']}|{x['operator']}" == f), None)
            if r is None:
                LOG.info("  %s → sem oferta agora", f)
                continue
            taxa = r.get("rate")
            ok = (r["cost"] or 0) <= max_custo
            LOG.info("  %s → custo %s, taxa %s, estoque %d %s",
                     f, r["cost"], taxa if taxa is not None else "n/d", r.get("count"),
                     "★ dentro do orçamento" if ok else "✗ acima do max_custo")
            if ok:
                dentro.append((r["cost"] or 0, f))
        dentro.sort()
        if dentro:
            LOG.info("mais barata dentro do teto (<= %s): %s a %s", max_custo, dentro[0][1], dentro[0][0])
        else:
            LOG.warning("nenhum favorito <= %s agora — confira preços/estoque no painel do sms-receiver", max_custo)

        if args.mode == "check":
            from playwright.sync_api import sync_playwright  # noqa: PLC0415
            with sync_playwright() as p:
                b = p.chromium.launch(headless=True, args=["--no-sandbox"])
                b.close()
            LOG.info("chromium ok — tudo pronto para o spike completo")
            result["ok"] = True
            return

        if cfg.get("signup_email_primeiro") and cfg.get("email"):
            # cadastro por e-mail — não compra SMS nenhum
            result["notes"].append("criação por e-mail primeiro (sem SMS)")
            criada = signup_flow_email(cfg, out, result)
            if not criada:
                return
            if not perfil_e_sessao(cfg, out, result):
                return
            result["ok"] = True
            result["notes"].append("conta criada e sessão validada")
            return

        order = escolher_compra(sms, cfg)
        pid = f"{order['provider']}:{order['id']}"
        result["order"] = {"pid": pid, "phone": order["phone"], "provider": order["provider"]}
        LOG.info("pedido comprado: %s (telefone %s)", pid, order["phone"])

        criada = signup_flow(cfg, order, sms, out, result)
        if not criada:
            LOG.warning("signup não confirmado — cancelando pedido")
            acao_segura(sms, pid, "cancel", result)
            return
        if not perfil_e_sessao(cfg, out, result):
            acao_segura(sms, pid, "cancel", result)
            result["notes"].append("sessão não validada — pedido SMS cancelado")
            return
        acao_segura(sms, pid, "finish", result)
        result["ok"] = True
        result["notes"].append("pedido SMS finalizado (finish)")
    except Exception as exc:  # noqa: BLE001
        LOG.exception("erro fatal")
        result["notes"].append(f"erro fatal: {exc!r}")
        pid = result.get("order", {}).get("pid")
        if pid:
            acao_segura(sms, pid, "cancel", result)
    finally:
        result["terminado_em"] = now_iso()
        (out / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n===== RESUMO =====")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"prints e log em: {out}")
        print("Cole aqui: result.json acima, o conteúdo de spike.log e os prints relevantes.")


if __name__ == "__main__":
    main()
