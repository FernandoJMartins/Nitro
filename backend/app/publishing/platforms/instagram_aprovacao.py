"""Login do Instagram com aprovação no outro aparelho ("toque no número").

Em vez de mandar código, o Instagram às vezes mostra um número na tela de quem
está entrando ("Abra a notificação no seu outro dispositivo e toque em 75") e
espera o dono tocar nesse número no celular onde a conta já está logada. O
app oficial então consulta `has_been_allowed.async` a cada ~7,5 s; quando a
resposta traz a ação `approve_from_another_device_async`, chamá-la devolve o
login.

O fork do instagrapi não tem esse fluxo. Aqui ficam as peças, todas sobre um
Client real do fork (métodos bloks_*): abrir a tela e ler o número, consultar
e concluir. Validado ao vivo em 2026-12-14.
"""
from __future__ import annotations

import json
import re
import time

APP_TELA = "com.bloks.www.ap.two_step_verification.approve_from_another_device"
APP_CONSULTA = "com.bloks.www.two_step_verification.has_been_allowed.async"
APP_FINAL = "com.bloks.www.ap.two_step_verification.approve_from_another_device_async"
QPL_MARKER = 36707139
VALIDADE_MIN = 10  # a tela do Nitro mostra o pedido como ativo por esse tempo
# Depois disso ainda se confere UMA vez antes de dar por expirado: no celular o
# navegador congela enquanto a pessoa está no Instagram tocando em "Fui eu".
ULTIMA_CHANCE_MIN = 30

_NUMERO = re.compile(r"(?:toque em|tap|toca en)\s+(\d{1,3})\b", re.IGNORECASE)


class AprovacaoFalhou(Exception):
    """O Instagram aprovou, mas não devolveu a sessão (ou recusou o pedido)."""


def _strings(client, result) -> list[str]:
    saida: list[str] = []
    client._bloks_collect_strings(result, saida)
    return saida


def _todas_strings(valor, saida: list[str]) -> list[str]:
    if isinstance(valor, str):
        saida.append(valor)
    elif isinstance(valor, dict):
        for v in valor.values():
            _todas_strings(v, saida)
    elif isinstance(valor, list):
        for v in valor:
            _todas_strings(v, saida)
    return saida


def numero_da_tela(result) -> str | None:
    """O número que o dono precisa tocar no celular."""
    for texto in _todas_strings(result, []):
        m = _NUMERO.search(texto)
        if m:
            return m.group(1)
    return None


def params_da_acao(client, result, app: str) -> dict | None:
    """Parâmetros literais (f4i) que a tela anexa a uma ação `app`."""
    alvo = json.dumps(app)
    for texto in _strings(client, result):
        i = texto.find(alvo)
        if i < 0:
            continue
        inicio = texto.find("(f4i", i)
        if inicio < 0:
            continue
        itens = client._bloks_expression_items(client._bloks_parenthesized_expression(texto, inicio))
        if len(itens) != 3:
            continue
        chaves = client._bloks_expression_items(itens[1])[1:]
        valores = client._bloks_expression_items(itens[2])[1:]
        if not chaves or len(chaves) != len(valores):
            continue
        try:
            return {json.loads(k): json.loads(v) for k, v in zip(chaves, valores)}
        except ValueError:  # valor calculado (não literal): não dá para reproduzir
            continue
    return None


def abrir_tela(client, entry_result, domain: str | None = None) -> dict | None:
    """Se o desafio é "aprovar no outro aparelho", abre a tela e devolve
    {numero, consulta, domain}. None quando o desafio é de outro tipo."""
    contexto = client.bloks_extract_context_data(entry_result, APP_TELA)
    if not contexto:
        return None
    tela = client.bloks_app(
        APP_TELA,
        {
            "client_input_params": {"aac": getattr(client, "caa_aac", "")},
            "server_params": {
                "context_data": contexto,
                "show_close_button": 0,
                "is_dismissable": 1,
                "device_id": client.uuid,
                "INTERNAL_INFRA_screen_id": "approve_from_another_device",
            },
        },
        domain=domain,
        login=True,
    )
    consulta = params_da_acao(client, tela, APP_CONSULTA)
    if not consulta:
        return None
    return {"numero": numero_da_tela(tela), "consulta": consulta, "domain": domain}


def _acao(client, app: str, server_params: dict, domain: str | None) -> dict:
    sp = {
        **server_params,
        "INTERNAL__latency_qpl_marker_id": QPL_MARKER,
        "INTERNAL__latency_qpl_instance_id": int(time.time() * 1000),
    }
    return client.bloks_async_action(app, {"server_params": sp, "client_input_params": {}}, domain=domain, login=True)


def verificar(client, pendente: dict) -> str:
    """Uma consulta: "aguardando" ou "aprovado" (login aplicado no client)."""
    domain = pendente.get("domain")
    resposta = _acao(client, APP_CONSULTA, pendente["consulta"], domain)
    final = params_da_acao(client, resposta, APP_FINAL)
    if not final:
        return "aguardando"
    resultado = _acao(client, APP_FINAL, final, domain)
    if not client.bloks_apply_login_response(resultado):
        raise AprovacaoFalhou("o Instagram aprovou, mas não devolveu a sessão — tente conectar de novo")
    return "aprovado"


_classe_erro = None


def erro_aprovacao(dados: dict) -> Exception:
    """Exceção AprovacaoPendente (subclasse de ChallengeError, que o fork deixa
    subir até o adapter) carregando {numero, consulta, domain}."""
    global _classe_erro
    if _classe_erro is None:
        from instagrapi.exceptions import ChallengeError  # noqa: PLC0415

        _classe_erro = type("AprovacaoPendente", (ChallengeError,), {})
    erro = _classe_erro(f"aprovação no outro aparelho: toque em {dados.get('numero') or '?'}")
    erro.aprovacao = dados
    return erro
