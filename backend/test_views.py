"""Consulta diária de views (offline: o Instagram é simulado)."""
import os
import uuid
from datetime import datetime, timedelta, timezone

os.environ["DATABASE_URL"] = "sqlite:///./_smoke_views.db"
os.environ["STORAGE_DIR"] = "./_smoke_views_storage"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.publishing.core import publications, views  # noqa: E402
from app.publishing.models import Account, Content, Publication  # noqa: E402
from app.publishing.platforms.base import PostStats  # noqa: E402
from app.publishing.platforms.instagram import InstagramAdapter  # noqa: E402

User.is_admin = property(lambda self: True)  # acesso sem assinatura
settings.storage_path.mkdir(parents=True, exist_ok=True)
c = TestClient(app)
AGORA = datetime.now(timezone.utc)
H = timedelta(hours=1)


class FakeClient:
    user_id = "77"
    chamadas: list = []
    resposta: object = {"items": []}

    def __init__(self, *_):
        pass

    def set_settings(self, _):
        pass

    def private_request(self, url, **_):
        FakeClient.chamadas.append(url)
        if isinstance(FakeClient.resposta, Exception):
            raise FakeClient.resposta
        return FakeClient.resposta


@pytest.fixture
def db(monkeypatch):
    FakeClient.chamadas = []
    views._ultima_consulta = None
    monkeypatch.setattr(
        publications, "adapter_for_platform", lambda _p, proxy=None: InstagramAdapter(proxy=proxy, client_factory=FakeClient)
    )
    s = SessionLocal()
    s.query(Publication).delete()
    s.query(Account).delete()
    s.commit()
    yield s
    s.close()


def _user():
    r = c.post("/api/v1/auth/register", json={"email": f"{uuid.uuid4().hex}@x.com", "senha": "segredo1"}).json()
    h = {"Authorization": f"Bearer {r['access_token']}"}
    return c.get("/api/v1/auth/me", headers=h).json()["id"], h


def _conta(db, uid=1, **kw):
    n = uuid.uuid4().hex[:8]
    a = Account(user_id=uid, nome_interno=n, username=n, session_data="{}", **{"status": "pronta", **kw})
    db.add(a)
    db.commit()
    return a


def _post(db, a, quando, kind="reel", **kw):
    ct = Content(user_id=a.user_id, kind=kind, caminho="x.mp4", approval_status="aprovado")
    db.add(ct)
    db.flush()
    p = Publication(content_id=ct.id, account_id=a.id, status="PUBLISHED", scheduled_at=quando, confirmado_em=quando, **kw)
    db.add(p)
    db.commit()
    return p


def _media(pk, quando, plays, **kw):
    return {"media": {"pk": pk, "taken_at": int(quando.timestamp()), "play_count": plays, "like_count": 3, **kw}}


def test_uma_chamada_casa_por_id_e_por_horario(db):
    a = _conta(db)
    novo = _post(db, a, AGORA - H, plataforma_id="111")
    antigo = _post(db, a, AGORA - 5 * H)
    sem_par = _post(db, a, AGORA - 50 * H)
    story = _post(db, a, AGORA - 5 * H, kind="story")
    FakeClient.resposta = {"items": [
        _media(111, AGORA - H, 1500),
        _media(222, AGORA - 5 * H - timedelta(minutes=2), 90),
        _media(333, AGORA - 20 * H, 7),  # postado fora do Nitro
        {"media": {"pk": 4, "taken_at": 1}},  # sem número
    ]}
    assert views.atualizar_views(db, a) == 2
    assert len(FakeClient.chamadas) == 1 and FakeClient.chamadas[0] == "clips/user/"
    assert (novo.views, antigo.views, antigo.plataforma_id, antigo.curtidas) == (1500, 90, "222", 3)
    assert sem_par.views is None and story.views is None


def test_cada_post_serve_a_uma_publicacao(db):
    a = _conta(db)
    p1, p2 = _post(db, a, AGORA - H), _post(db, a, AGORA - H + timedelta(minutes=3))
    r = views.casar([p1, p2], [PostStats("9", AGORA - H, 10, 0)])
    assert list(r) == [p1.id]


def test_uma_vez_por_dia_e_um_perfil_por_vez(db):
    a, b = _conta(db), _conta(db)
    for x in (a, b):
        _post(db, x, AGORA - H)
    FakeClient.resposta = {"items": []}
    ids = {a.id, b.id}
    for _ in range(5):
        views.atualizar_views_devidas(db, ids)
    assert len(FakeClient.chamadas) == 1, "espera entre um perfil e outro"
    for _ in range(5):
        views._ultima_consulta = None
        views.atualizar_views_devidas(db, ids)
    assert len(FakeClient.chamadas) == 2, "cada perfil só uma vez no dia"


@pytest.mark.parametrize("kw", [{"status": "erro"}, {"ativa": False}, {"automation_status": "pausada"}])
def test_nao_consulta_perfil_parado(db, kw):
    a = _conta(db, **kw)
    _post(db, a, AGORA - H)
    views.atualizar_views_devidas(db, {a.id})
    assert not FakeClient.chamadas


def test_nao_consulta_sem_reel_recente_sem_plano_ou_desligado(db, monkeypatch):
    a = _conta(db)
    _post(db, a, AGORA - timedelta(days=40))
    _post(db, a, AGORA - H, kind="story")
    views.atualizar_views_devidas(db, {a.id})
    _post(db, a, AGORA - H)
    views.atualizar_views_devidas(db, set())
    monkeypatch.setattr(settings, "views_diarias", False)
    views.atualizar_views_devidas(db, {a.id})
    assert not FakeClient.chamadas


@pytest.mark.parametrize("nome,dias", [("ClientThrottledError", 3), ("LoginRequired", 3), ("Timeout", 1)])
def test_erro_espera_e_nao_mexe_na_conta(db, nome, dias):
    a = _conta(db)
    _post(db, a, AGORA - H, views=50)
    FakeClient.resposta = type(nome, (Exception,), {})("x")
    assert views.atualizar_views(db, a) == 0
    assert (a.status, a.automation_status, a.ultimo_erro) == ("pronta", "ociosa", None)
    espera = views._aware(a.views_proxima_em) - AGORA
    assert timedelta(days=dias) <= espera < timedelta(days=dias, minutes=2)


def test_overview_e_lista_por_views(db):
    uid, h = _user()
    a, b = _conta(db, uid), _conta(db, uid)
    quando = AGORA - 2 * H
    _post(db, a, quando, views=100, views_em=AGORA)
    top = _post(db, b, quando, views=300, curtidas=4, views_em=AGORA)
    _post(db, a, quando)  # ainda sem número
    outro = _conta(db, uid + 999)
    _post(db, outro, quando, views=9999)
    v = c.get("/api/v1/publishing/overview?tz=UTC", headers=h).json()["views"]
    assert (v["total"], v["videos"]) == (400, 2)
    assert v["top"][0]["publication_id"] == top.id and v["top"][0]["curtidas"] == 4
    assert [x["views"] for x in v["por_conta"]] == [300, 100]
    assert v["calor"][quando.weekday()][quando.hour] == 200
    assert v["atualizado_em"]
    r = c.get("/api/v1/publishing/posts?grupo=postados&ordem=views", headers=h).json()["itens"]
    assert [i["views"] for i in r] == [300, 100]
    assert len(c.get("/api/v1/publishing/posts?grupo=postados", headers=h).json()["itens"]) == 3
