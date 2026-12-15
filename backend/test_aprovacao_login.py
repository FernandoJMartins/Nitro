"""Login com aprovação no outro aparelho ("toque no número").

O Instagram às vezes não manda código: mostra um número na tela de quem está
entrando e pede para tocar nesse número na notificação do celular onde a conta
já está logada. O Nitro precisa: achar o número, mostrá-lo na tela, consultar
se foi aprovado e concluir o login sozinho.

Offline: respostas do Instagram são sintéticas (mesmo formato bloks das reais).
Rodar: python -m pytest -q test_aprovacao_login.py
"""
import json
import os
import shutil
from datetime import datetime, timedelta, timezone

os.environ["DATABASE_URL"] = "sqlite:///./_smoke_aprov.db"
os.environ["STORAGE_DIR"] = "./_smoke_aprov_storage"
if os.path.exists("_smoke_aprov.db"):
    os.remove("_smoke_aprov.db")
shutil.rmtree("_smoke_aprov_storage", ignore_errors=True)

import pytest  # noqa: E402

pytest.importorskip("instagrapi")

from app.publishing.platforms import instagram_aprovacao as aprov  # noqa: E402
from app.publishing.platforms.base import PublishContext, SessionExpiredError  # noqa: E402
from app.publishing.platforms.instagram import InstagramAdapter, _default_client_factory  # noqa: E402

# ---------- respostas sintéticas (formato bloks real) ----------
TELA = {
    "layout": {
        "bloks_payload": {
            "tree": {
                "x": [
                    "Verifique seu outro dispositivo",
                    "Abra a notificação no seu outro dispositivo e toque em 75 para confirmar que é você.",
                    "75",
                    "Aguardando aprovação",
                ]
            },
            "ft": {
                "a": '\t(e2a (foa (e25 1) 7500 true (e24 (e1w (dnk "x") 36707139 (eud 1) '
                '"com.bloks.www.two_step_verification.has_been_allowed.async" '
                '(f4i (dkc "two_step_verification_context" "flow_source" "device_id" "spectra_reg_login_data") '
                '(dkc "CTX_POLL" "login_challenges" "dev-1" null))))))'
            },
        }
    },
    "status": "ok",
}
ENTRADA = {
    "layout": {
        "bloks_payload": {
            "action": '\t(e2f (dzw (fom 13784 35 "com.bloks.www.ap.two_step_verification.approve_from_another_device" '
            '45 "approve_from_another_device") (f6m 6 "params" (fma (f4i (dkc "server_params" "client_input_params") '
            '(dkc (f4i (dkc "context_data" "device_id") (dkc "CTX_TELA" "dev-1")) (f4i (dkc) (dkc))))))))'
        }
    },
    "status": "ok",
}
AGUARDANDO = {
    "layout": {"bloks_payload": {"action": '\t(dq8 "TWO_STEP_VERIFICATION_APPROVE_FROM_ANOTHER_DEVICE:is_loading" false)'}},
    "status": "ok",
}
APROVADO = {
    "layout": {
        "bloks_payload": {
            "action": '\t(e2f (e1w (e24 (e2f (e2e 10 (e25 0)))) 36707139 (eud 2) '
            '"com.bloks.www.ap.two_step_verification.approve_from_another_device_async" '
            '(f4i (dkc "context_data" "device_id") (dkc "CTX_FINAL" "dev-1"))))'
        }
    },
    "status": "ok",
}


def _cliente():
    return _default_client_factory(None)


# ---------- leitura da tela ----------
def test_numero_da_tela_em_portugues_e_ingles():
    assert aprov.numero_da_tela(TELA) == "75"
    en = {"x": "Open the notification on your other device and tap 42 to confirm it's you."}
    assert aprov.numero_da_tela(en) == "42"
    assert aprov.numero_da_tela(AGUARDANDO) is None


def test_params_da_acao_le_literais():
    c = _cliente()
    p = aprov.params_da_acao(c, TELA, aprov.APP_CONSULTA)
    assert p == {
        "two_step_verification_context": "CTX_POLL",
        "flow_source": "login_challenges",
        "device_id": "dev-1",
        "spectra_reg_login_data": None,
    }
    assert aprov.params_da_acao(c, AGUARDANDO, aprov.APP_CONSULTA) is None


def test_abrir_tela_devolve_numero_e_consulta():
    c = _cliente()
    chamadas = []

    def bloks_app(app, params, **kw):
        chamadas.append((app, params))
        return TELA

    c.bloks_app = bloks_app
    dados = aprov.abrir_tela(c, ENTRADA, domain="d.example")
    assert dados["numero"] == "75"
    assert dados["consulta"]["two_step_verification_context"] == "CTX_POLL"
    assert dados["domain"] == "d.example"
    app, params = chamadas[0]
    assert app == aprov.APP_TELA
    assert params["server_params"]["context_data"] == "CTX_TELA"


def test_abrir_tela_sem_aprovacao_devolve_none():
    assert aprov.abrir_tela(_cliente(), AGUARDANDO) is None


# ---------- consulta e finalização ----------
def _pendente():
    return {"numero": "75", "consulta": aprov.params_da_acao(_cliente(), TELA, aprov.APP_CONSULTA), "domain": None}


def test_verificar_aguardando():
    c = _cliente()
    c.bloks_async_action = lambda app, params, **kw: AGUARDANDO
    assert aprov.verificar(c, _pendente()) == "aguardando"


def test_verificar_aprovado_finaliza_login():
    c = _cliente()
    chamadas = []

    def bloks_async_action(app, params, **kw):
        chamadas.append((app, params))
        return APROVADO if app == aprov.APP_CONSULTA else {"status": "ok", "login": True}

    c.bloks_async_action = bloks_async_action
    c.bloks_apply_login_response = lambda r: bool(r.get("login"))
    assert aprov.verificar(c, _pendente()) == "aprovado"
    assert [a for a, _ in chamadas] == [aprov.APP_CONSULTA, aprov.APP_FINAL]
    assert chamadas[0][1]["server_params"]["two_step_verification_context"] == "CTX_POLL"
    final = chamadas[1][1]["server_params"]
    assert final["context_data"] == "CTX_FINAL" and final["device_id"] == "dev-1"


def test_verificar_aprovado_mas_sem_sessao_e_erro():
    c = _cliente()
    c.bloks_async_action = lambda app, params, **kw: APROVADO if app == aprov.APP_CONSULTA else {"status": "ok"}
    c.bloks_apply_login_response = lambda r: False
    with pytest.raises(aprov.AprovacaoFalhou):
        aprov.verificar(c, _pendente())


# ---------- o client do Nitro reconhece a tela durante o login ----------
def test_client_levanta_aprovacao_pendente_com_numero():
    c = _cliente()
    real = c.bloks_extract_context_data
    c.bloks_extract_context_data = lambda r, app: "CTX_ENTRY" if r is ENVIO else real(r, app)
    c.bloks_ap_two_step_verification_entrypoint = lambda ctx, domain=None: ENTRADA
    c.bloks_app = lambda app, params, **kw: TELA
    with pytest.raises(Exception) as info:
        c.bloks_caa_resolve_two_step_verification(ENVIO)
    assert type(info.value).__name__ == "AprovacaoPendente"
    assert info.value.aprovacao["numero"] == "75"


ENVIO = {"layout": {"bloks_payload": {"action": "envio"}}}


# ---------- adapter ----------
def _ctx(**kw):
    base = dict(
        account_username="perfil01", account_password="senha", session_data=None, proxy=None,
        media_path="", caption=None, audio_reference=None, kind="reel",
    )
    base.update(kw)
    return PublishContext(**base)


def _factory(login=None):
    criados = []

    def factory(proxy_url=None):
        c = _default_client_factory(proxy_url)
        c.set_settings_chamado = []
        original = c.set_settings

        def set_settings(s):
            c.set_settings_chamado.append(s)
            return original(s)

        c.set_settings = set_settings
        if login:
            c.login = lambda u, p, **k: login(c)
        criados.append(c)
        return c

    return factory, criados


def _levanta_aprovacao(c):
    raise aprov.erro_aprovacao({"numero": "75", "consulta": {"two_step_verification_context": "CTX"}, "domain": None})


def test_adapter_login_aprovacao_vira_desafio_com_numero():
    factory, criados = _factory(_levanta_aprovacao)
    with pytest.raises(SessionExpiredError) as info:
        InstagramAdapter(client_factory=factory).login(_ctx())
    assert "75" in str(info.value)
    dados = json.loads(info.value.pending_login_data)
    assert dados["tipo"] == "aprovacao" and dados["numero"] == "75"
    assert dados["consulta"] == {"two_step_verification_context": "CTX"}
    assert "uuids" in dados["settings"] and dados["criado_em"]
    assert len(criados) == 2  # sem cair no login legado


def test_adapter_login_ignora_pendente_de_aprovacao():
    """Nova tentativa de Conectar com uma aprovação antiga pendente: começa do
    zero (o blob de aprovação não é estado de client para reidratar)."""
    factory, criados = _factory(_levanta_aprovacao)
    pend = json.dumps({"tipo": "aprovacao", "numero": "10", "consulta": {}, "settings": {}, "criado_em": "x"})
    with pytest.raises(SessionExpiredError):
        InstagramAdapter(client_factory=factory).login(_ctx(pending_login_data=pend))
    assert all(not c.set_settings_chamado for c in criados)


def test_adapter_confirmar_aprovacao(monkeypatch):
    factory, criados = _factory()
    base = _default_client_factory(None).get_settings()
    pend = json.dumps({"tipo": "aprovacao", "numero": "75", "consulta": {"a": 1}, "domain": None,
                       "settings": base, "criado_em": datetime.now(timezone.utc).isoformat()})
    adapter = InstagramAdapter(client_factory=factory)

    monkeypatch.setattr(aprov, "verificar", lambda c, p: "aguardando")
    assert adapter.confirmar_aprovacao(_ctx(pending_login_data=pend)) is None
    assert criados[-1].set_settings_chamado[0]["uuids"] == base["uuids"]  # mesmo aparelho da tentativa

    def aprovado(c, p):
        c.authorization_data = {"ds_user_id": "9", "user": "perfil01"}
        return "aprovado"

    monkeypatch.setattr(aprov, "verificar", aprovado)
    sessao = adapter.confirmar_aprovacao(_ctx(pending_login_data=pend))
    assert json.loads(sessao)["authorization_data"]["ds_user_id"] == "9"


# ---------- API ----------
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.publishing.models import Account  # noqa: E402
from app.routers import pub_accounts  # noqa: E402


@pytest.fixture(scope="module")
def api():
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    c = TestClient(app)
    email = sorted(settings.admin_emails_set)[0] if settings.admin_emails_set else "a@a.com"
    tok = c.post("/api/v1/auth/register", json={"email": email, "senha": "segredo1"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    r = c.post("/api/v1/publishing/accounts", json={"nome_interno": "A", "username": "perfil_a", "senha": "x"}, headers=h)
    return c, h, r.json()["id"]


class _FakeAdapter:
    resultado = None  # o que confirmar_aprovacao devolve
    pendente = None  # o que login levanta

    def open(self):
        pass

    def close(self):
        pass

    def check_session(self, ctx):
        return False

    def login(self, ctx):
        erro = SessionExpiredError("login: toque em 75 no celular")
        erro.pending_login_data = _FakeAdapter.pendente
        raise erro

    def confirmar_aprovacao(self, ctx):
        return _FakeAdapter.resultado


def _pend(minutos_atras=0):
    return json.dumps({"tipo": "aprovacao", "numero": "75", "consulta": {}, "settings": {},
                       "criado_em": (datetime.now(timezone.utc) - timedelta(minutes=minutos_atras)).isoformat()})


def test_api_conectar_mostra_numero_e_conclui(api, monkeypatch):
    c, h, acc = api
    monkeypatch.setattr(pub_accounts, "adapter_for_platform", lambda *a, **k: _FakeAdapter())
    _FakeAdapter.pendente = _pend()
    r = c.post(f"/api/v1/publishing/accounts/{acc}/connect", headers=h)
    assert r.status_code == 400
    conta = next(a for a in c.get("/api/v1/publishing/accounts", headers=h).json() if a["id"] == acc)
    assert conta["aprovacao_numero"] == "75"
    assert conta["status"] == "aprovacao"

    _FakeAdapter.resultado = None
    r = c.post(f"/api/v1/publishing/accounts/{acc}/approval", headers=h)
    assert r.status_code == 200 and r.json() == {"status": "aguardando", "numero": "75"}

    _FakeAdapter.resultado = json.dumps({"authorization_data": {"ds_user_id": "1"}})
    r = c.post(f"/api/v1/publishing/accounts/{acc}/approval", headers=h)
    assert r.json()["status"] == "aprovado"
    conta = next(a for a in c.get("/api/v1/publishing/accounts", headers=h).json() if a["id"] == acc)
    assert conta["status"] == "pronta" and conta["aprovacao_numero"] is None
    db = SessionLocal()
    a = db.get(Account, acc)
    assert a.session_data and a.pending_login_data is None and a.ultimo_erro is None
    db.close()


def test_api_aprovacao_expirada(api, monkeypatch):
    c, h, acc = api
    monkeypatch.setattr(pub_accounts, "adapter_for_platform", lambda *a, **k: _FakeAdapter())
    db = SessionLocal()
    a = db.get(Account, acc)
    a.pending_login_data = _pend(minutos_atras=40)
    a.status = "aprovacao"
    db.commit()
    db.close()
    conta = next(x for x in c.get("/api/v1/publishing/accounts", headers=h).json() if x["id"] == acc)
    assert conta["aprovacao_numero"] is None
    _FakeAdapter.resultado = json.dumps({"authorization_data": {"ds_user_id": "1"}})  # nem consulta
    r = c.post(f"/api/v1/publishing/accounts/{acc}/approval", headers=h)
    assert r.json()["status"] == "expirado"
    db = SessionLocal()
    assert db.get(Account, acc).pending_login_data is None
    db.close()


def test_api_aprovacao_sem_pendencia(api):
    c, h, acc = api
    r = c.post(f"/api/v1/publishing/accounts/{acc}/approval", headers=h)
    assert r.status_code == 409


def _pendurar(acc, pend):
    db = SessionLocal()
    a = db.get(Account, acc)
    a.pending_login_data = pend
    a.status = "aprovacao"
    a.session_data = None
    db.commit()
    db.close()


def test_validade_cobre_ida_e_volta_ao_instagram():
    from app.publishing.platforms import instagram_aprovacao as ap
    assert ap.VALIDADE_MIN >= 10


def test_api_aprovacao_vencida_ainda_confere_uma_ultima_vez(api, monkeypatch):
    """Celular: o navegador congela enquanto a pessoa está no Instagram; ao
    voltar, a tela consulta já vencida — se ela aprovou nesse meio tempo, conecta."""
    c, h, acc = api
    monkeypatch.setattr(pub_accounts, "adapter_for_platform", lambda *a, **k: _FakeAdapter())
    _pendurar(acc, _pend(minutos_atras=15))
    _FakeAdapter.resultado = json.dumps({"authorization_data": {"ds_user_id": "1"}})
    r = c.post(f"/api/v1/publishing/accounts/{acc}/approval", headers=h)
    assert r.json()["status"] == "aprovado"
    db = SessionLocal()
    a = db.get(Account, acc)
    assert a.status == "pronta" and a.session_data and a.pending_login_data is None
    db.close()


def test_api_aprovacao_vencida_sem_aprovar_expira(api, monkeypatch):
    c, h, acc = api
    monkeypatch.setattr(pub_accounts, "adapter_for_platform", lambda *a, **k: _FakeAdapter())
    _pendurar(acc, _pend(minutos_atras=15))
    _FakeAdapter.resultado = None
    r = c.post(f"/api/v1/publishing/accounts/{acc}/approval", headers=h)
    assert r.json()["status"] == "expirado"
    db = SessionLocal()
    a = db.get(Account, acc)
    assert a.status == "erro" and a.pending_login_data is None
    db.close()


def test_api_aprovacao_sem_numero_fui_eu(api, monkeypatch):
    """Variante "Foi você? Fui eu / Não fui eu": a tela não tem número."""
    c, h, acc = api
    monkeypatch.setattr(pub_accounts, "adapter_for_platform", lambda *a, **k: _FakeAdapter())
    pend = json.loads(_pend())
    pend["numero"] = None
    _pendurar(acc, json.dumps(pend))
    _FakeAdapter.resultado = None
    r = c.post(f"/api/v1/publishing/accounts/{acc}/approval", headers=h)
    assert r.json() == {"status": "aguardando", "numero": None}
