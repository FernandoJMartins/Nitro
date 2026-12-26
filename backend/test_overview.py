"""Início (dashboard), listas de posts e miniaturas."""
import os
import uuid
from datetime import datetime, timedelta, timezone

os.environ["DATABASE_URL"] = "sqlite:///./_smoke_overview.db"
os.environ["STORAGE_DIR"] = "./_smoke_overview_storage"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.publishing.models import Account, Content, Publication  # noqa: E402
from app.routers.pub_overview import motivo_curto  # noqa: E402

User.is_admin = property(lambda self: True)  # acesso sem assinatura
settings.storage_path.mkdir(parents=True, exist_ok=True)
c = TestClient(app)
P = "/api/v1/publishing"
AGORA = datetime.now(timezone.utc)


@pytest.fixture
def user():
    email = f"{uuid.uuid4().hex[:8]}@x.com"
    r = c.post("/api/v1/auth/register", json={"email": email, "senha": "segredo1"}).json()
    h = {"Authorization": f"Bearer {r['access_token']}"}
    uid = c.get("/api/v1/auth/me", headers=h).json()["id"]
    return uid, h, r["access_token"]


def _conta(uid, **kw):
    with SessionLocal() as db:
        n = uuid.uuid4().hex[:8]
        a = Account(user_id=uid, nome_interno=n, username=n, **{"status": "pronta", "automation_status": "ociosa", **kw})
        db.add(a)
        db.commit()
        return a.id


def _post(uid, conta, status, quando, erro=None, arquivo=True):
    nome = f"generated/{uuid.uuid4().hex}.jpg"
    if arquivo:
        (settings.storage_path / "generated").mkdir(exist_ok=True)
        Image.new("RGB", (720, 1280), "red").save(settings.storage_path / nome)
    with SessionLocal() as db:
        ct = Content(user_id=uid, kind="reel", caminho=nome, approval_status="aprovado")
        db.add(ct)
        db.flush()
        db.add(
            Publication(
                content_id=ct.id, account_id=conta, status=status, scheduled_at=quando, erro=erro,
                confirmado_em=quando if status == "PUBLISHED" else None,
                falhou_em=quando if status == "FAILED" else None,
            )
        )
        db.commit()
        return ct.id


def test_overview_conta_so_os_posts_do_usuario(user):
    uid, h, _ = user
    a, parada = _conta(uid), _conta(uid, status="erro", automation_status="pausada", ultimo_erro="Sessão caiu")
    _post(uid, a, "PUBLISHED", AGORA)
    _post(uid, a, "PUBLISHED", AGORA - timedelta(days=3))
    _post(uid, a, "PUBLISHED", AGORA - timedelta(days=60))  # fora do período
    _post(uid, a, "FAILED", AGORA, "Proxy indisponível: timeout")
    _post(uid, a, "PENDING", AGORA + timedelta(days=2))
    _post(uid, parada, "PENDING", AGORA + timedelta(days=2))
    r = c.get(f"{P}/overview?dias=30", headers=h).json()
    assert (r["hoje"]["postados"], r["hoje"]["falhas"]) == (1, 1)
    assert len(r["por_dia"]) == 30 and sum(d["postados"] for d in r["por_dia"]) == 2
    assert sum(map(sum, r["calor"])) == 2
    assert r["motivos"] == [{"motivo": "Proxy fora do ar", "total": 1}]
    assert [x["account_id"] for x in r["atencao"]] == [parada]
    assert [x["account_id"] for x in r["proximos"]] == [a], "perfil parado não aparece como próximo"

    outro = c.post("/api/v1/auth/register", json={"email": f"{uuid.uuid4().hex}@x.com", "senha": "segredo1"}).json()
    r2 = c.get(f"{P}/overview", headers={"Authorization": f"Bearer {outro['access_token']}"}).json()
    assert r2["contas"] == 0 and sum(map(sum, r2["calor"])) == 0 and r2["proximos"] == []


def test_calor_usa_o_fuso_do_usuario(user):
    uid, h, _ = user
    a = _conta(uid)
    quando = (AGORA - timedelta(days=2)).replace(hour=1, minute=0)  # 22h do dia anterior em SP
    _post(uid, a, "PUBLISHED", quando)
    r = c.get(f"{P}/overview?tz=America/Sao_Paulo", headers=h).json()
    assert r["calor"][(quando.weekday() - 1) % 7][22] == 1
    assert c.get(f"{P}/overview?tz=nada", headers=h).status_code == 200


def test_listas_e_paginacao(user):
    uid, h, _ = user
    a = _conta(uid)
    for i in range(3):
        _post(uid, a, "PENDING", AGORA + timedelta(hours=3 - i))
    _post(uid, a, "FAILED", AGORA, "x", arquivo=False)
    r = c.get(f"{P}/posts?grupo=fila&limit=2", headers=h).json()
    assert r["tem_mais"] and len(r["itens"]) == 2
    assert r["itens"][0]["scheduled_at"] < r["itens"][1]["scheduled_at"]
    f = c.get(f"{P}/posts?grupo=falhas", headers=h).json()["itens"]
    assert len(f) == 1 and f[0]["tem_arquivo"] is False
    assert c.get(f"{P}/posts?grupo=outro", headers=h).status_code == 422


def test_miniatura_e_arquivo_so_do_dono(user):
    uid, h, tok = user
    ct = _post(uid, _conta(uid), "PENDING", AGORA)
    r = c.get(f"{P}/content/{ct}/thumb?token={tok}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert c.get(f"{P}/content/{ct}/file?token={tok}").status_code == 200
    outro = c.post("/api/v1/auth/register", json={"email": f"{uuid.uuid4().hex}@x.com", "senha": "segredo1"}).json()
    for q in ("thumb", "file"):
        assert c.get(f"{P}/content/{ct}/{q}?token={outro['access_token']}").status_code == 404
        assert c.get(f"{P}/content/{ct}/{q}").status_code in (401, 403)


def test_miniatura_continua_depois_de_apagar_o_video(user):
    uid, h, tok = user
    ct = _post(uid, _conta(uid), "PUBLISHED", AGORA)
    assert c.get(f"{P}/content/{ct}/thumb?token={tok}").status_code == 200
    with SessionLocal() as db:
        (settings.storage_path / db.get(Content, ct).caminho).unlink()
    assert c.get(f"{P}/content/{ct}/thumb?token={tok}").status_code == 200
    assert c.get(f"{P}/content/{ct}/file?token={tok}").status_code == 404


@pytest.mark.parametrize("erro,motivo", [
    ("Proxy indisponível: timeout", "Proxy fora do ar"),
    ("Sessão caiu, sem relação com o proxy", "Perfil desconectado"),
    ("429 Too Many Requests", "Limite do Instagram"),
    (None, "Outros"),
])
def test_motivo_curto(erro, motivo):
    assert motivo_curto(erro) == motivo
