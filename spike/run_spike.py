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

# ---------------------------------------------------------------- seletores (melhor esforço)
PHONE_SELECTORS = [
    "input[name='emailOrPhone']",
    "input[aria-label='Mobile Number or Email']",
    "input[aria-label='Mobile number or email']",
    "input[aria-label='Celular ou e-mail']",
    "input[type='text']",
]
FULL_NAME_SELECTORS = [
    "input[name='fullName']",
    "input[aria-label='Full Name']",
    "input[aria-label='Full name']",
    "input[aria-label='Nome completo']",
]
USERNAME_SELECTORS = [
    "input[name='username']",
    "input[aria-label='Username']",
    "input[aria-label='Nome de usuário']",
]
PASSWORD_SELECTORS = [
    "input[name='password']",
    "input[aria-label='Password']",
    "input[aria-label='Senha']",
]
CODE_SELECTORS = [
    "input[name='email_confirmation_code']",
    "input[aria-label='Confirmation Code']",
    "input[aria-label='Confirmation code']",
    "input[aria-label='Código de confirmação']",
    "input[inputmode='numeric']",
]
SUBMIT_SELECTORS = [
    "button[type='submit']",
    "button:has-text('Next')",
    "button:has-text('Avançar')",
    "button:has-text('Confirm')",
    "button:has-text('Confirmar')",
    "button:has-text('Sign up')",
    "button:has-text('Cadastre-se')",
]
# telas pós-criação que dá para dispensar ("Agora não")
DISMISS_SELECTORS = [
    "button:has-text('Not Now')",
    "button:has-text('Agora não')",
    "button:has-text('Skip')",
    "button:has-text('Pular')",
]

UA_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
USERNAME_BAD = re.compile(r"^[._]|[._]$|\.\.|__|\._|_\.")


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
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, payload: dict | None = None):
        r = requests.post(f"{self.base}{path}", json=payload or {}, timeout=self.timeout)
        r.raise_for_status()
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
            loc.click()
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

    cc, numero = split_phone(order["phone"], cfg["phone_country_code"])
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
            page.goto(cfg.get("instagram_url", "https://www.instagram.com/accounts/emailsignup/"),
                      wait_until="domcontentloaded", timeout=60000)
            page.wait_for_load_state("domcontentloaded")

        def preencher_telefone():
            # país: tenta o primeiro select de país que tenha o código configurado
            for sel in ["select[title*='Country']", "select[aria-label*='Country']",
                        "select[aria-label*='País']"]:
                try:
                    loc = page.locator(sel).first
                    loc.wait_for(state="visible", timeout=4000)
                    loc.select_option(label=re.compile(re.escape(cc)))
                    LOG.info("país selecionado via %r", sel)
                    break
                except Exception:  # noqa: BLE001
                    continue
            fill_first(page, PHONE_SELECTORS, numero)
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

        def preencher_codigo():
            codigo = sms.wait_code(pid, cfg.get("code_timeout_min", 8))
            LOG.info("código recebido: %s", codigo)
            fill_first(page, CODE_SELECTORS, codigo)
            click_first(page, SUBMIT_SELECTORS)

        try:
            run_step(page, out, "01_cadastro_aberto", abrir_cadastro)
            run_step(page, out, "02_telefone", preencher_telefone)
            run_step(page, out, "03_nome", preencher_nome)
            run_step(page, out, "04_username", preencher_username)
            run_step(page, out, "05_senha", preencher_senha)
            run_step(page, out, "06_nascimento", preencher_nascimento)
            run_step(page, out, "07_codigo_sms", preencher_codigo)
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

    O operador decide olhando preço/taxa/estoque/saldo (veja --mode check, que
    cruza os favoritos do sms-receiver com os preços)."""
    provider = (cfg.get("provider") or "").strip()
    country = (cfg.get("country") or "").strip()
    operator = (cfg.get("operator") or "any").strip()
    if not provider:
        sys.exit("config.json: informe o `provider` que você quer usar (não existe modo automático).")
    if not country:
        sys.exit("config.json: informe o `country` escolhido (qualquer país, ex.: 'usa').")
    LOG.info("compra escolhida: %s / %s / %s", provider, country, operator)
    return sms.buy(provider, country, operator)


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
        favs = sms.favs()
        LOG.info("favoritos (%d): %s", len(favs), ", ".join(favs) if favs else "nenhum")
        for f in favs:
            r = next((x for x in rows if f"{x['provider']}|{x['country']}|{x['operator']}" == f), None)
            if r:
                taxa = r.get("rate")
                LOG.info("  %s → custo %s, taxa %s, estoque %d", f, r["cost"],
                         taxa if taxa is not None else "n/d", r.get("count"))
            else:
                LOG.info("  %s → sem oferta agora", f)

        if args.mode == "check":
            from playwright.sync_api import sync_playwright  # noqa: PLC0415
            with sync_playwright() as p:
                b = p.chromium.launch(headless=True, args=["--no-sandbox"])
                b.close()
            LOG.info("chromium ok — tudo pronto para o spike completo")
            result["ok"] = True
            return

        order = escolher_compra(sms, cfg)
        pid = f"{order['provider']}:{order['id']}"
        result["order"] = {"pid": pid, "phone": order["phone"], "provider": order["provider"]}
        LOG.info("pedido comprado: %s (telefone %s)", pid, order["phone"])

        criada = signup_flow(cfg, order, sms, out, result)
        if not criada:
            LOG.warning("signup não confirmado — cancelando pedido")
            sms.act(pid, "cancel")
            result["notes"].append("pedido SMS cancelado")
            return
        if not perfil_e_sessao(cfg, out, result):
            sms.act(pid, "cancel")
            result["notes"].append("sessão não validada — pedido SMS cancelado")
            return
        sms.act(pid, "finish")
        result["ok"] = True
        result["notes"].append("pedido SMS finalizado (finish)")
    except Exception as exc:  # noqa: BLE001
        LOG.exception("erro fatal")
        result["notes"].append(f"erro fatal: {exc!r}")
        pid = result.get("order", {}).get("pid")
        if pid:
            try:
                sms.act(pid, "cancel")
                result["notes"].append("pedido SMS cancelado (erro fatal)")
            except Exception as e2:  # noqa: BLE001
                result["notes"].append(f"falha ao cancelar pedido: {e2!r}")
    finally:
        result["terminado_em"] = now_iso()
        (out / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n===== RESUMO =====")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"prints e log em: {out}")
        print("Cole aqui: result.json acima, o conteúdo de spike.log e os prints relevantes.")


if __name__ == "__main__":
    main()
