"""Publicação agendada NUNCA entra com a senha sozinha.

Caso real (2026-12-15): a sessão de duas contas caiu; a cada post agendado o
Nitro tentava login com senha (3 tentativas por post, vários posts por dia).
O Instagram tratou como tentativa de invasão, a dona trocou as senhas e o
Nitro seguiu tentando com a senha antiga. Sessão caída = conta para e pede
reconexão manual.
"""
import os
import uuid
from datetime import datetime, timezone

os.environ["DATABASE_URL"] = "sqlite:///./_smoke_relogin.db"
os.environ["STORAGE_DIR"] = "./_smoke_relogin_storage"

import pytest  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.publishing.core import publications  # noqa: E402
from app.publishing.core.publications import execute_publication  # noqa: E402
from app.publishing.models import Account, Content, Publication  # noqa: E402
from app.publishing.platforms.base import PlatformAdapter  # noqa: E402

import app.models  # noqa: E402,F401  (registra as tabelas)


class _SessaoCaida(PlatformAdapter):
    name = "instagram"
    logins = 0

    def __init__(self, *, proxy=None, **kwargs):
        super().__init__(proxy=proxy)

    def open(self):
        pass

    def close(self):
        pass

    def check_session(self, ctx):
        self.motivo_sessao = "LoginRequired: login_required"
        return False

    def login(self, ctx):
        _SessaoCaida.logins += 1
        return "sessao-nova"

    def create_reel(self, ctx):
        raise AssertionError("não devia publicar sem sessão")

    create_story = set_caption = select_audio = attach_link = create_reel

    def publish(self, ctx):
        raise AssertionError("não devia publicar sem sessão")

    def confirm_publication(self, ctx, result):
        return False


@pytest.fixture
def pub(monkeypatch):
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    monkeypatch.setitem(publications.ADAPTERS, "instagram", _SessaoCaida)
    _SessaoCaida.logins = 0
    db = SessionLocal()
    conta = Account(user_id=1, nome_interno="A", username=f"perfil_{uuid.uuid4().hex[:8]}", status="pronta",
                    automation_status="ociosa", session_data='{"velha": 1}')
    conta.senha_enc = "qualquer"
    db.add(conta)
    db.flush()
    conteudo = Content(user_id=1, kind="reel", caminho="x.mp4")
    db.add(conteudo)
    db.flush()
    p = Publication(content_id=conteudo.id, account_id=conta.id, status="PENDING",
                    scheduled_at=datetime.now(timezone.utc))
    db.add(p)
    db.commit()
    yield db, p, conta
    db.close()


def test_sessao_caida_nao_tenta_senha_e_pausa_conta(pub):
    db, p, conta = pub
    execute_publication(db, p)
    db.refresh(p)
    db.refresh(conta)
    assert _SessaoCaida.logins == 0
    assert conta.status == "erro" and conta.automation_status == "pausada"
    assert "reconecte" in (conta.ultimo_erro or "").lower()
    assert p.status == "FAILED"  # sem novas tentativas: cada uma seria outro login


def test_motivo_real_da_queda_fica_registrado(pub):
    """Sem o motivo não dá para saber se o Instagram derrubou a sessão ou se
    foi só uma falha de rede/proxy na checagem."""
    db, p, conta = pub
    execute_publication(db, p)
    db.refresh(conta)
    assert "LoginRequired: login_required" in conta.ultimo_erro
