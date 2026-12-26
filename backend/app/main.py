"""Ponto de entrada da API (FastAPI)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from .config import settings
from .database import Base, engine
from .publishing import models as pub_models  # noqa: F401 — registra as tabelas em Base.metadata
from .publishing.core.workers import start_background_scheduler
from .billing.retention import start_retention_worker
from .routers import (
    admin,
    auth,
    billing,
    folders,
    media,
    notifications,
    phrases,
    pub_accounts,
    pub_content,
    pub_dashboard,
    pub_overview,
    pub_shared_stories,
    upscale,
    videos,
)

# Cria as tabelas que ainda não existem. (Em produção, trocar por migrations/Alembic.)
Base.metadata.create_all(bind=engine)


def _ensure_column(table: str, column: str, ddl_type: str) -> None:
    """Mini-migração idempotente: adiciona uma coluna nova a uma tabela já existente.

    Como o projeto usa create_all (sem Alembic), bancos antigos não ganham colunas
    novas automaticamente. Isso cobre esse caso sem quebrar bancos novos.
    """
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return
    existentes = {c["name"] for c in insp.get_columns(table)}
    if column not in existentes:
        with engine.begin() as conn:
            conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {column} {ddl_type}'))


_ensure_column("generated_videos", "tipo_video", "VARCHAR(16)")
# SaaS: assinatura no usuário
_ensure_column("pub_proxies", "tipo_ip", "VARCHAR(16)")
_ensure_column("pub_proxies", "provedor_ip", "VARCHAR(255)")
_ensure_column("users", "plano", "VARCHAR(16)")
_ensure_column("users", "assinatura_status", "VARCHAR(32)")
_ensure_column("users", "stripe_customer_id", "VARCHAR(64)")
_ensure_column("users", "stripe_subscription_id", "VARCHAR(64)")
_ensure_column("users", "periodo_fim", "TIMESTAMP WITH TIME ZONE")
_ensure_column("users", "acesso_manual_ate", "TIMESTAMP WITH TIME ZONE")
_ensure_column("users", "bloqueado", "BOOLEAN DEFAULT FALSE")
_ensure_column("phrase_types", "share_slug", "VARCHAR(32)")
_ensure_column("pub_proxies", "nome_interno", "VARCHAR(100)")
# bancos antigos: a coluna legada "nome" (host:porta) vira o nome interno inicial
_insp = inspect(engine)
if "pub_proxies" in _insp.get_table_names() and "nome" in {c["name"] for c in _insp.get_columns("pub_proxies")}:
    with engine.begin() as conn:
        conn.execute(text("UPDATE pub_proxies SET nome_interno = nome WHERE nome_interno IS NULL OR nome_interno = ''"))
        # a coluna "nome" não existe mais no model; removê-la evita NotNullViolation em novos inserts
        conn.execute(text("ALTER TABLE pub_proxies DROP COLUMN nome"))
_ensure_column("pub_accounts", "senha_enc", "TEXT")
_ensure_column("pub_accounts", "sessionid_enc", "TEXT")
_ensure_column("pub_accounts", "pending_login_data", "TEXT")
_ensure_column("pub_accounts", "ultimo_erro_em", "TIMESTAMP")
_ensure_column("pub_accounts", "ativa", "BOOLEAN DEFAULT TRUE")
_ensure_column("pub_accounts", "posts_por_ciclo", "INTEGER")
_ensure_column("pub_accounts", "horas_por_ciclo", "FLOAT")
_ensure_column("pub_defaults", "posts_por_ciclo", "INTEGER DEFAULT 0")
_ensure_column("pub_defaults", "horas_por_ciclo", "FLOAT DEFAULT 0")
_ensure_column("pub_accounts", "horarios_selecionados", "TEXT")
_ensure_column("pub_defaults", "horarios_selecionados", "TEXT")
_ensure_column("pub_accounts", "idioma", "VARCHAR(8)")
_ensure_column("pub_accounts", "fingerprint", "TEXT")
_ensure_column("pub_accounts", "views_proxima_em", "TIMESTAMP WITH TIME ZONE")
_ensure_column("pub_publications", "plataforma_id", "VARCHAR(64)")
_ensure_column("pub_publications", "views", "INTEGER")
_ensure_column("pub_publications", "curtidas", "INTEGER")
_ensure_column("pub_publications", "views_em", "TIMESTAMP WITH TIME ZONE")
_ensure_column("pub_contents", "link", "TEXT")
_ensure_column("pub_contents", "link_posicao", "VARCHAR(16)")
_ensure_column("pub_contents", "texto_extra", "TEXT")
# posição PRÓPRIA do texto extra: TOTALMENTE livre (x/y = fração da tela
# 0..1, arrastada no preview) — independente da posição do link, e o texto
# extra é desenhado à parte, nunca concatenado ao texto principal (bug antigo:
# os dois viravam um bloco só na legenda nativa).
_ensure_column("pub_contents", "texto_extra_x", "FLOAT")
_ensure_column("pub_contents", "texto_extra_y", "FLOAT")
_ensure_column("pub_story_plans", "texto", "TEXT")
_ensure_column("pub_story_plans", "link", "TEXT")
_ensure_column("pub_story_plans", "link_posicao", "VARCHAR(16)")
_ensure_column("pub_story_plans", "texto_extra", "TEXT")
_ensure_column("pub_story_plans", "texto_extra_x", "FLOAT")
_ensure_column("pub_story_plans", "texto_extra_y", "FLOAT")

app = FastAPI(title="Vídeos em Massa API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(billing.router)
app.include_router(admin.router)
app.include_router(folders.router)
app.include_router(media.router)
app.include_router(notifications.router)
app.include_router(phrases.router)
app.include_router(upscale.router)
app.include_router(videos.router)
app.include_router(pub_accounts.router)
app.include_router(pub_content.router)
app.include_router(pub_dashboard.router)
app.include_router(pub_overview.router)
app.include_router(pub_shared_stories.router)


@app.on_event("startup")
def _start_publishing_scheduler() -> None:
    start_background_scheduler()
    start_retention_worker()
    # registra a versão da biblioteca do Instagram (detecta atualização) e já
    # consulta a última release em segundo plano, para o painel abrir rápido
    import threading

    from .services import lib_monitor

    lib_monitor.registrar_versao()
    threading.Thread(target=lib_monitor._ultima_versao, name="lib-monitor", daemon=True).start()

    # teste diário de login + aviso no Telegram quando surgir alerta
    from .services.login_canary import start_canary_worker
    from .services.notifier import start_alert_watcher

    start_canary_worker()
    start_alert_watcher()


@app.get("/health", tags=["infra"])
def health():
    return {"status": "ok"}
