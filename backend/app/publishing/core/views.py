"""Views dos reels: UMA consulta por dia, por perfil.

A lista de reels do próprio perfil já traz as views de todos de uma vez, então
nunca se consulta vídeo por vídeo. Abrir telas do Nitro não gera consulta: elas
leem o último número salvo.

Só entram perfis conectados que postaram reel pelo Nitro nos últimos 30 dias. Se
o Instagram reclamar, o perfil fica alguns dias sem ser consultado; a consulta
nunca faz login nem muda a situação da conta.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...config import settings
from ..models import Account, Content, Publication
from ..platforms.base import PostStats, PublishContext, SessionExpiredError, ThrottledError
from .logging import log_event

logger = logging.getLogger("nitro.publishing")

INTERVALO = timedelta(hours=24)
PAUSA_APOS_RECLAMACAO = timedelta(days=3)
ENTRE_PERFIS = timedelta(minutes=10)
PERIODO = timedelta(days=30)
# posts antigos não têm o id salvo: casa pelo horário (postado -> confirmado leva minutos)
TOLERANCIA = timedelta(minutes=20)

_ultima_consulta: datetime | None = None


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _reels_postados(db: Session, account_id: int, desde: datetime) -> list[Publication]:
    return list(
        db.scalars(
            select(Publication)
            .join(Content)
            .where(
                Publication.account_id == account_id,
                Publication.status == "PUBLISHED",
                Publication.confirmado_em >= desde,
                Content.kind == "reel",
            )
        )
    )


def casar(pubs: list[Publication], stats: list[PostStats]) -> dict[int, PostStats]:
    """publication.id -> números. Primeiro pelo id salvo; o que sobrar, pelo
    horário mais próximo (cada post da plataforma serve a uma publicação só)."""
    por_id = {s.external_id: s for s in stats}
    achados = {p.id: por_id.pop(p.plataforma_id) for p in pubs if p.plataforma_id in por_id}
    pares = sorted(
        (abs(_aware(p.confirmado_em) - s.postado_em), p.id, s.external_id)
        for p in pubs
        if p.id not in achados and not p.plataforma_id
        for s in por_id.values()
    )
    for distancia, pub_id, external_id in pares:
        if distancia > TOLERANCIA:
            break
        if pub_id not in achados and external_id in por_id:
            achados[pub_id] = por_id.pop(external_id)
    return achados


def atualizar_views(db: Session, account: Account) -> int:
    """Consulta o perfil uma vez e salva os números. Devolve quantos vídeos casaram."""
    from .publications import _proxy_dict, adapter_for_platform  # noqa: PLC0415 — evita import circular

    agora = datetime.now(timezone.utc)
    # marca ANTES de consultar: se o processo cair no meio, não repete no reinício
    account.views_proxima_em = agora + INTERVALO
    db.commit()

    proxy = _proxy_dict(account.proxy)
    adapter = adapter_for_platform(account.platform, proxy)
    ctx = PublishContext(
        account_username=account.username,
        account_password=None,  # a consulta nunca faz login
        session_data=account.session_data,
        proxy=proxy,
        media_path="",
        caption=None,
        audio_reference=None,
        kind="reel",
        fingerprint=account.fingerprint,
    )
    try:
        adapter.open()
        stats = adapter.list_reel_stats(ctx)
    except Exception as exc:  # noqa: BLE001 — views são um extra: nunca afetam a conta nem as postagens
        if isinstance(exc, (ThrottledError, SessionExpiredError)):
            account.views_proxima_em = agora + PAUSA_APOS_RECLAMACAO
        db.commit()
        log_event(db, f"Não deu para ler as views: {str(exc)[:300]}", account_id=account.id, nivel="aviso")
        return 0
    finally:
        adapter.close()

    achados = casar(pubs := _reels_postados(db, account.id, agora - PERIODO), stats)
    for p in pubs:
        if s := achados.get(p.id):
            p.plataforma_id, p.views, p.curtidas, p.views_em = s.external_id, s.views, s.curtidas, agora
    db.commit()
    log_event(db, f"Views atualizadas em {len(achados)} de {len(pubs)} vídeos (o Instagram listou {len(stats)})", account_id=account.id)
    return len(achados)


def atualizar_views_devidas(db: Session, permitidas) -> None:
    """Chamada a cada ciclo do agendador: no máximo UM perfil por vez, espaçados."""
    global _ultima_consulta
    agora = datetime.now(timezone.utc)
    if not settings.views_diarias or (_ultima_consulta and agora - _ultima_consulta < ENTRE_PERFIS):
        return
    contas = db.scalars(
        select(Account)
        .where(
            Account.status == "pronta",
            Account.ativa.is_(True),
            Account.automation_status != "pausada",
            or_(Account.views_proxima_em.is_(None), Account.views_proxima_em <= agora),
        )
        .order_by(Account.id)
    )
    for account in contas:
        if account.id not in permitidas or not _reels_postados(db, account.id, agora - PERIODO):
            continue
        _ultima_consulta = agora
        try:
            atualizar_views(db, account)
        except Exception:  # noqa: BLE001 — nunca derruba o ciclo de postagem
            db.rollback()
            logger.exception("Falha ao atualizar views da conta %s", account.id)
        return
