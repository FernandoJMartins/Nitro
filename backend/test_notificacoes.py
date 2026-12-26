"""Notificações push: cifra, inscrição, preferências e avisos do fluxo de publicação.
Offline: o serviço de push é simulado."""
import os
import uuid
from datetime import datetime, timezone

os.environ["DATABASE_URL"] = "sqlite:///./_smoke_push.db"
os.environ["STORAGE_DIR"] = "./_smoke_push_storage"

import jwt  # noqa: E402
import pytest  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import PushSubscription  # noqa: E402
from app.publishing.core import publications  # noqa: E402
from app.publishing.models import Account, Content, Proxy, Publication  # noqa: E402
from app.publishing.platforms.base import PlatformAdapter  # noqa: E402
from app.services import push  # noqa: E402

settings.storage_path.mkdir(parents=True, exist_ok=True)
c = TestClient(app)
URL = "/api/v1/notifications"
P256 = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"


def _usuario():
    r = c.post("/api/v1/auth/register", json={"email": f"{uuid.uuid4().hex[:8]}@x.com", "senha": "segredo1"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return c.get("/api/v1/auth/me", headers=h).json()["id"], h


def _inscrever(h, endpoint=None):
    endpoint = endpoint or f"https://web.push.apple.com/{uuid.uuid4().hex}"
    r = c.post(f"{URL}/subscribe", json={"endpoint": endpoint, "p256dh": P256, "auth": AUTH}, headers=h)
    assert r.status_code == 204, r.text
    return endpoint


@pytest.fixture
def enviados(monkeypatch):
    lista = []
    monkeypatch.setattr(push, "_enviar", lambda e, p, a, dados: lista.append((e, dados)) or 201)
    # envio na própria thread, para o teste enxergar o resultado
    monkeypatch.setattr(push._pool, "submit", lambda f, *a: f(*a))
    return lista


def test_cifra_bate_com_o_exemplo_da_rfc8291():
    efemera = ec.derive_private_key(
        int.from_bytes(push.b64u_dec("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1()
    )
    corpo = push.cifrar(
        b"When I grow up, I want to be a watermelon", P256, AUTH,
        salt=push.b64u_dec("DGv6ra1nlYgDCS1FRnbzlw"), efemera=efemera,
    )
    assert push.b64u(corpo) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6"
        "PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )


def test_cabecalho_vapid(monkeypatch):
    visto = {}

    class R:
        ok, status_code, text = True, 201, ""

    monkeypatch.setattr(push.requests, "post", lambda url, **k: visto.update(k, url=url) or R())
    assert push._enviar("https://web.push.apple.com/abc", P256, AUTH, {"titulo": "é"}) == 201
    token = visto["headers"]["Authorization"].split("t=")[1].split(",")[0]
    dados = jwt.decode(token, push._vapid().public_key(), algorithms=["ES256"], audience="https://web.push.apple.com")
    assert dados["sub"].startswith("https://")
    assert visto["allow_redirects"] is False


@pytest.mark.parametrize("endpoint", [
    "http://web.push.apple.com/a", "https://localhost/a", "https://169.254.169.254/a",
    "https://push.apple.com.evil.com/a", "https://fcm.googleapis.com:8443/a", "https://fcm.googleapis.com@evil.com/a",
    "https://x:abc/",
])
def test_endpoint_estranho_recusado(endpoint):
    _, h = _usuario()
    r = c.post(f"{URL}/subscribe", json={"endpoint": endpoint, "p256dh": P256, "auth": AUTH}, headers=h)
    assert r.status_code == 400


def test_chave_invalida_recusada():
    _, h = _usuario()
    for p, a in (("abc", AUTH), (P256, "abc"), ("é", AUTH)):
        r = c.post(f"{URL}/subscribe", json={"endpoint": "https://web.push.apple.com/a", "p256dh": p, "auth": a}, headers=h)
        assert r.status_code == 400


def test_tudo_ligado_por_padrao_e_preferencia_respeitada(enviados):
    uid, h = _usuario()
    _inscrever(h)
    prefs = c.get(URL, headers=h).json()["prefs"]
    assert set(prefs) == set(push.TIPOS) and all(prefs.values())
    push.avisar_publicado(uid, "perfil", "reel")
    assert enviados[-1][1]["titulo"].startswith("Aprovado!")
    for _ in range(2):  # cria e depois atualiza
        assert c.put(f"{URL}/prefs", json={**prefs, "reel_publicado": False}, headers=h).status_code == 200
    push.avisar_publicado(uid, "perfil", "reel")
    assert len(enviados) == 1
    push.avisar_publicado(uid, "perfil", "story")
    assert len(enviados) == 2


def test_aparelho_segue_quem_esta_logado(enviados):
    a, ha = _usuario()
    b, hb = _usuario()
    e = _inscrever(ha)
    _inscrever(hb, e)
    push.avisar_desconectado(a, "x")
    assert enviados == []
    c.post(f"{URL}/unsubscribe", json={"endpoint": e}, headers=ha)  # não é mais dele: não remove
    push.avisar_desconectado(b, "x")
    assert len(enviados) == 1
    assert c.post(f"{URL}/test", json={"endpoint": e}, headers=ha).status_code == 502
    assert c.post(f"{URL}/test", json={"endpoint": e}, headers=hb).status_code == 204
    c.post(f"{URL}/unsubscribe", json={"endpoint": e}, headers=hb)
    push.avisar_desconectado(b, "x")
    assert len(enviados) == 2


def test_inscricao_morta_e_apagada_e_erro_de_rede_nao(monkeypatch):
    uid, h = _usuario()
    morto, fora = _inscrever(h), _inscrever(h)

    def envio(e, *_):
        if e == fora:
            raise OSError("rede")
        return 410

    monkeypatch.setattr(push, "_enviar", envio)
    assert push.entregar(uid, None, {}) == 0
    with SessionLocal() as db:
        assert [s.endpoint for s in db.query(PushSubscription).filter_by(user_id=uid)] == [fora]


def test_senha_do_proxy_nao_vai_no_aviso(enviados):
    uid, h = _usuario()
    _inscrever(h)
    push.avisar_falha(uid, "x", "reel", "erro em socks5://joao:s3nha@1.2.3.4:80 " + "z" * 500)
    corpo = enviados[0][1]["corpo"]
    assert "s3nha" not in corpo and len(corpo) < 200


# ---------- fluxo de publicação ----------
class _Fake(PlatformAdapter):
    name = "instagram"
    sessao = True
    confirma = True

    def __init__(self, *, proxy=None, **kwargs):
        super().__init__(proxy=proxy)

    def _nada(self, *a):
        pass

    open = close = create_reel = create_story = set_caption = select_audio = attach_link = login = _nada

    def check_session(self, ctx):
        return self.sessao

    def publish(self, ctx):
        return None

    def confirm_publication(self, ctx, result):
        return self.confirma


def _publicar(monkeypatch, uid, kind="reel", sessao=True, confirma=True, tentativas=0, proxy=False):
    monkeypatch.setitem(publications.ADAPTERS, "instagram", _Fake)
    monkeypatch.setattr(_Fake, "sessao", sessao)
    monkeypatch.setattr(_Fake, "confirma", confirma)
    with SessionLocal() as db:
        conta = Account(user_id=uid, nome_interno="A", username=f"p_{uuid.uuid4().hex[:6]}", status="pronta",
                        automation_status="ociosa", session_data="{}")
        if proxy:
            conta.proxy = Proxy(user_id=uid, nome_interno="p", host="h", porta=1)

            def fora(_db, p):
                p.status, p.ultimo_erro = "vermelho", "timeout"
                return p

            monkeypatch.setattr(publications, "check_proxy", fora)
        conteudo = Content(user_id=uid, kind=kind, caminho="x.mp4")
        db.add_all([conta, conteudo])
        db.flush()
        p = Publication(content_id=conteudo.id, account_id=conta.id, status="PENDING", tentativas=tentativas,
                        scheduled_at=datetime.now(timezone.utc))
        db.add(p)
        db.commit()
        publications.execute_publication(db, p)
        return p.status


@pytest.mark.parametrize("cenario,status,titulos", [
    (dict(), "PUBLISHED", ["Aprovado! ✅"]),
    (dict(kind="story"), "PUBLISHED", ["Aprovado! ✅"]),
    (dict(confirma=False), "RETRYING", []),  # ainda vai tentar de novo: não avisa
    (dict(confirma=False, tentativas=2), "FAILED", ["Reel não foi postado ❌"]),
    (dict(kind="story", confirma=False, tentativas=2), "FAILED", ["Story não foi postado ❌"]),
    (dict(sessao=False), "FAILED", ["Reel não foi postado ❌", "Perfil desconectado ⚠️"]),
    (dict(proxy=True), "RETRYING", ["Perfil sem conexão ⚠️"]),
])
def test_avisos_da_publicacao(monkeypatch, enviados, cenario, status, titulos):
    uid, h = _usuario()
    _inscrever(h)
    assert _publicar(monkeypatch, uid, **cenario) == status
    assert [d["titulo"] for _, d in enviados] == titulos


def test_falha_no_push_nao_afeta_a_publicacao(monkeypatch):
    uid, h = _usuario()
    _inscrever(h)

    def quebra(*a):
        raise RuntimeError("pool encerrado")

    monkeypatch.setattr(push._pool, "submit", quebra)
    assert _publicar(monkeypatch, uid) == "PUBLISHED"
