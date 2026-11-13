#!/usr/bin/env python3
"""Leitor da caixa temp-mail própria (fviainboxes.com).

Endpoint público: GET /messages?username=<user>&domain=<domain> -> {result: [...]}.
Sem login, sem navegador, sem proxy — só HTTP. Ideal para o fluxo automático.
"""
import logging
import re
import time

import requests

LOG = logging.getLogger("spike.dropinbox")

BASE = "https://fviainboxes.com"


def ler_codigo(email: str, timeout_min: float, poll_s: int = 5) -> str | None:
    """Polla a caixa até achar um código de 6 dígitos (prioriza o e-mail mais novo)."""
    user, _, domain = email.partition("@")
    if not user or not domain:
        LOG.warning("e-mail inválido para o drop inbox: %r", email)
        return None
    url = f"{BASE}/messages?username={user}&domain={domain}"
    deadline = time.monotonic() + timeout_min * 60
    while time.monotonic() < deadline:
        msgs = []
        try:
            msgs = (requests.get(url, timeout=15).json().get("result")) or []
        except Exception as exc:  # noqa: BLE001
            LOG.warning("leitura da caixa falhou: %r", exc)
        # do mais novo para o mais antigo (o código do IG é o e-mail mais recente)
        for m in reversed(msgs):
            corpo = " ".join(str(m.get(k) or "") for k in ("subject", "text", "body", "html"))
            cod = re.search(r"\b(\d{6})\b", corpo)
            if cod:
                LOG.info("código encontrado na caixa: %s", cod.group(1))
                return cod.group(1)
        time.sleep(poll_s)
    LOG.warning("código não apareceu na caixa em %.1f min", timeout_min)
    return None
