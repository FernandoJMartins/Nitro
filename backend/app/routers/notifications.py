"""Notificações push: aparelhos inscritos e quais tipos o usuário quer receber."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_authenticated_user
from ..models import NotificationPrefs, PushSubscription, User
from ..services import push

router = APIRouter(prefix="/api/v1/notifications", tags=["notificações"])

MAX_APARELHOS = 20


class Prefs(BaseModel):
    """Tudo ligado por padrão."""

    model_config = ConfigDict(from_attributes=True)

    reel_publicado: bool = True
    story_publicado: bool = True
    reel_falhou: bool = True
    story_falhou: bool = True
    perfil_desconectado: bool = True


class NotificationsOut(BaseModel):
    chave_publica: str
    prefs: Prefs


class Endpoint(BaseModel):
    endpoint: str = Field(max_length=1024)


class Inscricao(Endpoint):
    p256dh: str = Field(max_length=128)
    auth: str = Field(max_length=64)


@router.get("", response_model=NotificationsOut)
def get_notifications(user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    prefs = db.get(NotificationPrefs, user.id)
    return NotificationsOut(
        chave_publica=push.chave_publica(),
        prefs=Prefs.model_validate(prefs) if prefs is not None else Prefs(),
    )


@router.put("/prefs", response_model=Prefs)
def save_prefs(body: Prefs, user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    db.merge(NotificationPrefs(user_id=user.id, **body.model_dump()))
    db.commit()
    return body


@router.post("/subscribe", status_code=204)
def subscribe(body: Inscricao, user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    if not push.endpoint_valido(body.endpoint) or not push.chaves_validas(body.p256dh, body.auth):
        raise HTTPException(400, "Este navegador não é compatível com as notificações do Nitro.")
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        sub = PushSubscription(endpoint=body.endpoint)
        db.add(sub)
    # o aparelho passa a ser de quem está logado nele agora
    sub.user_id, sub.p256dh, sub.auth = user.id, body.p256dh, body.auth
    db.flush()
    antigos = db.scalars(
        select(PushSubscription)
        .where(PushSubscription.user_id == user.id, PushSubscription.id != sub.id)
        .order_by(PushSubscription.id.desc())
        .offset(MAX_APARELHOS - 1)
    )
    for antigo in list(antigos):
        db.delete(antigo)
    db.commit()


@router.post("/unsubscribe", status_code=204)
def unsubscribe(body: Endpoint, user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    sub = db.scalar(
        select(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint, PushSubscription.user_id == user.id
        )
    )
    if sub is not None:
        db.delete(sub)
        db.commit()


@router.post("/test", status_code=204)
def send_test(body: Endpoint, user: User = Depends(get_authenticated_user)):
    dados = {"titulo": "Notificações ativadas 🔔", "corpo": "É assim que o Nitro vai te avisar.", "url": "/notificacoes"}
    if not push.entregar(user.id, None, dados, endpoint=body.endpoint):
        raise HTTPException(502, "Não deu para enviar o teste. Desative e ative as notificações neste aparelho.")
