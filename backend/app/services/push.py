"""Notificações push (Web Push) para os aparelhos do usuário — PWA instalado ou navegador.

Implementa direto o padrão (RFC 8291 = cifra, RFC 8292 = VAPID) com cryptography +
PyJWT, que o projeto já usa. O envio roda em threads próprias e NUNCA levanta
exceção: uma falha aqui não pode atrapalhar a publicação.

A chave VAPID é derivada de SECRET_KEY (nada novo para configurar). Se SECRET_KEY
mudar, cada aparelho se inscreve de novo sozinho ao abrir o Nitro.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from urllib.parse import urlparse

import jwt
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import select

from ..config import settings
from ..database import SessionLocal
from ..models import NotificationPrefs, PushSubscription

logger = logging.getLogger("nitro.push")

TIPOS = ("reel_publicado", "story_publicado", "reel_falhou", "story_falhou", "perfil_desconectado")
TTL_SEGUNDOS = 24 * 3600  # aparelho desligado: o aviso espera até 1 dia
# O endpoint vem do navegador e o servidor faz POST nele: só aceita os serviços de
# push conhecidos, para ninguém apontar o servidor para um endereço interno.
_HOSTS = ("fcm.googleapis.com",)
_SUFIXOS = (".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")
_ORDEM_P256 = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="push")


def b64u(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def b64u_dec(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def endpoint_valido(endpoint: str) -> bool:
    try:
        u = urlparse(endpoint)
        porta = u.port
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return (
        u.scheme == "https"
        and porta in (None, 443)
        and not u.username
        and (host in _HOSTS or host.endswith(_SUFIXOS))
    )


def chaves_validas(p256dh: str, auth: str) -> bool:
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64u_dec(p256dh))
        return len(b64u_dec(auth)) == 16
    except ValueError:
        return False


def _hkdf(salt: bytes, ikm: bytes, info: bytes, tamanho: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=tamanho, salt=salt, info=info).derive(ikm)


def _ponto(chave: ec.EllipticCurvePublicKey) -> bytes:
    return chave.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


@lru_cache(maxsize=1)
def _vapid() -> ec.EllipticCurvePrivateKey:
    semente = _hkdf(b"nitro-vapid", settings.secret_key.encode(), b"p256", 48)
    return ec.derive_private_key(int.from_bytes(semente, "big") % (_ORDEM_P256 - 1) + 1, ec.SECP256R1())


def chave_publica() -> str:
    """applicationServerKey que o navegador usa ao se inscrever."""
    return b64u(_ponto(_vapid().public_key()))


def cifrar(texto: bytes, p256dh: str, auth: str, *, salt: bytes | None = None, efemera=None) -> bytes:
    """Corpo aes128gcm da RFC 8291 (salt/efemera só são informados nos testes)."""
    salt = salt or os.urandom(16)
    efemera = efemera or ec.generate_private_key(ec.SECP256R1())
    destino_raw = b64u_dec(p256dh)
    destino = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), destino_raw)
    nosso = _ponto(efemera.public_key())
    segredo = efemera.exchange(ec.ECDH(), destino)
    ikm = _hkdf(b64u_dec(auth), segredo, b"WebPush: info\x00" + destino_raw + nosso, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    cabecalho = salt + (4096).to_bytes(4, "big") + bytes([len(nosso)]) + nosso
    return cabecalho + AESGCM(cek).encrypt(nonce, texto + b"\x02", None)


def _contato() -> str:
    # a Apple recusa o token se o contato for localhost/http
    url = settings.app_url or ""
    return url if url.startswith("https://") else "https://nitroflow.site"


def _enviar(endpoint: str, p256dh: str, auth: str, dados: dict) -> int:
    """POST no serviço de push. Devolve o status HTTP."""
    u = urlparse(endpoint)
    token = jwt.encode(
        {"aud": f"https://{u.hostname}", "exp": int(time.time()) + 12 * 3600, "sub": _contato()},
        _vapid(),
        algorithm="ES256",
    )
    r = requests.post(
        endpoint,
        data=cifrar(json.dumps(dados, ensure_ascii=False).encode(), p256dh, auth),
        headers={
            "Authorization": f"vapid t={token}, k={chave_publica()}",
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(TTL_SEGUNDOS),
            "Urgency": "high",
        },
        timeout=10,
        allow_redirects=False,
    )
    if not r.ok:
        logger.warning("push recusado por %s: %s %s", u.hostname, r.status_code, r.text[:200])
    return r.status_code


def entregar(user_id: int, tipo: str | None, dados: dict, endpoint: str | None = None) -> int:
    """Envia agora aos aparelhos do usuário; devolve quantos aceitaram.
    tipo=None (teste) ignora as preferências; endpoint limita a um aparelho."""
    with SessionLocal() as db:
        if tipo is not None:
            prefs = db.get(NotificationPrefs, user_id)
            if prefs is not None and not getattr(prefs, tipo):
                return 0
        consulta = select(PushSubscription).where(PushSubscription.user_id == user_id)
        if endpoint is not None:
            consulta = consulta.where(PushSubscription.endpoint == endpoint)
        aparelhos = [(s.id, s.endpoint, s.p256dh, s.auth) for s in db.scalars(consulta)]

    aceitos, mortos = 0, []
    for sid, destino, p256dh, auth in aparelhos:
        try:
            status = _enviar(destino, p256dh, auth, dados)
        except Exception as exc:  # noqa: BLE001 — um aparelho com problema não segura os outros
            logger.warning("falha ao enviar push: %s", type(exc).__name__)
            continue
        if status in (404, 410):  # app removido ou permissão retirada
            mortos.append(sid)
        elif 200 <= status < 300:
            aceitos += 1
    if mortos:
        with SessionLocal() as db:
            for sid in mortos:
                sub = db.get(PushSubscription, sid)
                if sub is not None:
                    db.delete(sub)
            db.commit()
    return aceitos


def _entregar_seguro(user_id: int, tipo: str, dados: dict) -> None:
    try:
        entregar(user_id, tipo, dados)
    except Exception:  # noqa: BLE001
        logger.exception("falha ao notificar usuário %s", user_id)


def notificar(user_id: int, tipo: str, titulo: str, corpo: str, url: str) -> None:
    """Agenda o aviso em segundo plano e volta na hora. Nunca levanta exceção."""
    try:
        _pool.submit(_entregar_seguro, user_id, tipo, {"titulo": titulo, "corpo": corpo, "url": url})
    except Exception:  # noqa: BLE001 — ex.: servidor desligando
        logger.exception("falha ao agendar notificação")


# ---------- avisos do Nitro ----------
def _resumo(motivo: str) -> str:
    motivo = re.sub(r"//[^/\s@]+@", "//", " ".join((motivo or "").split()))  # sem usuário:senha de proxy
    return motivo if len(motivo) <= 160 else motivo[:159] + "…"


def _nome(kind: str) -> str:
    return "Story" if kind == "story" else "Reel"


def avisar_publicado(user_id: int, username: str, kind: str) -> None:
    tipo = "story_publicado" if kind == "story" else "reel_publicado"
    notificar(user_id, tipo, "Aprovado! ✅", f"{_nome(kind)} postado em @{username}.", "/publicacao")


def avisar_falha(user_id: int, username: str, kind: str, motivo: str) -> None:
    tipo = "story_falhou" if kind == "story" else "reel_falhou"
    notificar(user_id, tipo, f"{_nome(kind)} não foi postado ❌", f"@{username}: {_resumo(motivo)}", "/publicacao")


def avisar_desconectado(user_id: int, username: str) -> None:
    notificar(
        user_id, "perfil_desconectado", "Perfil desconectado ⚠️",
        f"@{username} saiu do Instagram. Reconecte para voltar a postar.", "/contas",
    )


def avisar_proxy_fora(user_id: int, username: str) -> None:
    notificar(
        user_id, "perfil_desconectado", "Perfil sem conexão ⚠️",
        f"O proxy de @{username} não responde e os posts foram pausados.", "/contas",
    )
