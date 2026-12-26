"""Dados da tela Início (dashboard) e das listas visuais de publicação."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, get_user_for_file
from ..models import User
from ..publishing.models import Account, Content, Publication
from ..publishing.schemas import CalendarItem
from ..services import thumbs

router = APIRouter(prefix="/api/v1/publishing", tags=["publishing"])

EM_ESPERA = ("PENDING", "RETRYING", "UPLOADING", "PROCESSING")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _fuso(nome: str) -> ZoneInfo:
    try:
        return ZoneInfo(nome)
    except Exception:  # noqa: BLE001 — nome inválido vindo do navegador
        return ZoneInfo("America/Sao_Paulo")


def motivo_curto(erro: str | None) -> str:
    """Resume a mensagem técnica num motivo que dá para agrupar e entender."""
    t = (erro or "").lower()
    if t.startswith("proxy"):
        return "Proxy fora do ar"
    if "sess" in t or "login" in t:
        return "Perfil desconectado"
    if "proxy" in t:
        return "Proxy fora do ar"
    if "429" in t or "limit" in t:
        return "Limite do Instagram"
    if "confirmad" in t or "inconclusivo" in t:
        return "Sem confirmação"
    return "Outros"


def conta_parada(a: Account) -> bool:
    return not a.ativa or a.status != "pronta" or a.automation_status == "pausada"


def item_de(p: Publication) -> CalendarItem:
    c = p.content
    return CalendarItem(
        publication_id=p.id,
        content_id=p.content_id,
        account_id=p.account_id,
        account_username=p.account.username,
        kind=c.kind,
        status=p.status,
        scheduled_at=_aware(p.scheduled_at),
        caminho=c.caminho,
        quando=_aware(p.confirmado_em or p.falhou_em or p.scheduled_at),
        legenda=c.legenda,
        erro=p.erro,
        parado=p.status in ("PENDING", "RETRYING") and conta_parada(p.account),
        tem_arquivo=(settings.storage_path / c.caminho).is_file(),
        views=p.views,
        curtidas=p.curtidas,
        views_em=_aware(p.views_em) if p.views_em else None,
    )


class Dia(BaseModel):
    dia: date
    postados: int
    falhas: int


class PorConta(BaseModel):
    username: str
    postados: int
    falhas: int


class Motivo(BaseModel):
    motivo: str
    total: int


class Atencao(BaseModel):
    account_id: int
    username: str
    motivo: str


class Hoje(BaseModel):
    postados: int
    falhas: int
    na_fila: int


class ViewsConta(BaseModel):
    username: str
    views: int
    videos: int


class ViewsOut(BaseModel):
    """Views dos reels postados no período (última consulta diária de cada perfil)."""

    total: int
    videos: int
    atualizado_em: datetime | None
    top: list[CalendarItem]
    por_conta: list[ViewsConta]
    # média de views por post em [dia da semana][hora]; None = nenhum post ali
    calor: list[list[int | None]]


class OverviewOut(BaseModel):
    hoje: Hoje
    por_dia: list[Dia]
    # calor[dia da semana, 0 = segunda][hora 0-23] = posts publicados no período
    calor: list[list[int]]
    por_conta: list[PorConta]
    motivos: list[Motivo]
    atencao: list[Atencao]
    proximos: list[CalendarItem]
    contas: int
    views: ViewsOut


def _views(db: Session, user: User, inicio: datetime, fuso: ZoneInfo) -> ViewsOut:
    pubs = list(
        db.scalars(
            select(Publication)
            .join(Content)
            .where(
                Content.user_id == user.id,
                Publication.status == "PUBLISHED",
                Publication.confirmado_em >= inicio,
                Publication.views.is_not(None),
            )
            .options(joinedload(Publication.content), joinedload(Publication.account))
            .order_by(Publication.views.desc(), Publication.id.desc())
        )
    )
    contas: dict[str, ViewsConta] = {}
    grade: dict[tuple[int, int], list[int]] = {}
    for p in pubs:
        c = contas.setdefault(p.account.username, ViewsConta(username=p.account.username, views=0, videos=0))
        c.views += p.views
        c.videos += 1
        local = _aware(p.confirmado_em).astimezone(fuso)
        grade.setdefault((local.weekday(), local.hour), []).append(p.views)
    return ViewsOut(
        total=sum(p.views for p in pubs),
        videos=len(pubs),
        atualizado_em=max((_aware(p.views_em) for p in pubs if p.views_em), default=None),
        top=[item_de(p) for p in pubs[:5]],
        por_conta=sorted(contas.values(), key=lambda c: (-c.views, c.username)),
        calor=[
            [round(sum(v) / len(v)) if (v := grade.get((d, h))) else None for h in range(24)] for d in range(7)
        ],
    )


@router.get("/overview", response_model=OverviewOut)
def overview(
    dias: int = Query(30, ge=7, le=90),
    tz: str = "America/Sao_Paulo",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fuso = _fuso(tz)
    hoje = datetime.now(fuso).date()
    primeiro = hoje - timedelta(days=dias - 1)
    inicio = datetime(primeiro.year, primeiro.month, primeiro.day, tzinfo=fuso).astimezone(timezone.utc)

    linhas = db.execute(
        select(Publication.status, Publication.confirmado_em, Publication.falhou_em, Publication.erro, Account.username)
        .join(Content, Publication.content_id == Content.id)
        .join(Account, Publication.account_id == Account.id)
        .where(
            Content.user_id == user.id,
            or_(
                and_(Publication.status == "PUBLISHED", Publication.confirmado_em >= inicio),
                and_(Publication.status == "FAILED", Publication.falhou_em >= inicio),
            ),
        )
    ).all()

    ok_dia, falha_dia, ok_conta, falha_conta, motivos = Counter(), Counter(), Counter(), Counter(), Counter()
    calor = [[0] * 24 for _ in range(7)]
    for status, confirmado, falhou, erro, username in linhas:
        if status == "PUBLISHED":
            local = _aware(confirmado).astimezone(fuso)
            ok_dia[local.date()] += 1
            ok_conta[username] += 1
            calor[local.weekday()][local.hour] += 1
        else:
            falha_dia[_aware(falhou).astimezone(fuso).date()] += 1
            falha_conta[username] += 1
            motivos[motivo_curto(erro)] += 1

    amanha = hoje + timedelta(days=1)
    fim_hoje = datetime(amanha.year, amanha.month, amanha.day, tzinfo=fuso).astimezone(timezone.utc)
    base = select(Publication).join(Content).where(Content.user_id == user.id, Publication.status.in_(EM_ESPERA))
    espera = list(db.scalars(base.where(Publication.scheduled_at < fim_hoje)))
    na_fila = sum(1 for p in espera if not conta_parada(p.account))
    contas = list(db.scalars(select(Account).where(Account.user_id == user.id).order_by(Account.username)))
    rodando = [a.id for a in contas if not conta_parada(a)]
    proximos = db.scalars(
        base.where(Publication.account_id.in_(rodando)).order_by(Publication.scheduled_at).limit(12)
    )

    nomes = sorted(set(ok_conta) | set(falha_conta), key=lambda n: (-(ok_conta[n] + falha_conta[n]), n))
    dias_lista = [primeiro + timedelta(days=i) for i in range(dias)]
    return OverviewOut(
        hoje=Hoje(postados=ok_dia[hoje], falhas=falha_dia[hoje], na_fila=na_fila),
        por_dia=[Dia(dia=d, postados=ok_dia[d], falhas=falha_dia[d]) for d in dias_lista],
        calor=calor,
        por_conta=[PorConta(username=n, postados=ok_conta[n], falhas=falha_conta[n]) for n in nomes],
        motivos=[Motivo(motivo=m, total=n) for m, n in motivos.most_common()],
        atencao=[
            Atencao(account_id=a.id, username=a.username, motivo=motivo_curto(a.ultimo_erro))
            for a in contas
            if a.ativa and a.ultimo_erro and (a.status == "erro" or a.automation_status == "pausada")
        ],
        proximos=[item_de(p) for p in proximos],
        contas=len(contas),
        views=_views(db, user, inicio, fuso),
    )


class PostsOut(BaseModel):
    itens: list[CalendarItem]
    tem_mais: bool


@router.get("/posts", response_model=PostsOut)
def posts(
    grupo: Literal["fila", "postados", "falhas"] = "fila",
    ordem: Literal["recentes", "views"] = "recentes",
    limit: int = Query(60, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fila (mais próximo primeiro), postados e falhas (mais recente primeiro)."""
    stmt = select(Publication).join(Content).where(Content.user_id == user.id)
    if grupo == "fila":
        stmt = stmt.where(Publication.status.in_(EM_ESPERA)).order_by(Publication.scheduled_at, Publication.id)
    elif grupo == "postados":
        stmt = stmt.where(Publication.status == "PUBLISHED")
        if ordem == "views":
            stmt = stmt.where(Publication.views.is_not(None)).order_by(Publication.views.desc())
        stmt = stmt.order_by(
            Publication.confirmado_em.desc(), Publication.id.desc()
        )
    else:
        stmt = stmt.where(Publication.status == "FAILED").order_by(Publication.falhou_em.desc(), Publication.id.desc())
    pubs = list(db.scalars(stmt.limit(limit + 1)))
    return PostsOut(itens=[item_de(p) for p in pubs[:limit]], tem_mais=len(pubs) > limit)


def _conteudo(db: Session, user: User, content_id: int) -> Content:
    c = db.get(Content, content_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Conteúdo não encontrado.")
    return c


@router.get("/content/{content_id}/thumb")
def content_thumb(content_id: int, user: User = Depends(get_user_for_file), db: Session = Depends(get_db)):
    return thumbs.resposta(_conteudo(db, user, content_id).caminho)


@router.get("/content/{content_id}/file")
def content_file(content_id: int, user: User = Depends(get_user_for_file), db: Session = Depends(get_db)):
    path = settings.storage_path / _conteudo(db, user, content_id).caminho
    if not path.is_file():
        raise HTTPException(404, "O arquivo deste post já foi apagado.")
    return FileResponse(path)
