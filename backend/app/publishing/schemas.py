"""Schemas de entrada/saída do módulo de Publicação Automatizada Multicontas."""
from __future__ import annotations

from datetime import datetime

import re

from pydantic import BaseModel, ConfigDict, field_validator


# ---------- Proxies ----------
class ProxyCreate(BaseModel):
    nome_interno: str | None = None  # vazio = padrão host:porta
    protocolo: str = "socks5"
    host: str
    porta: int
    usuario: str | None = None
    senha: str | None = None


class ProxyUpdate(BaseModel):
    """Edição de proxy: só os campos enviados mudam; senha "" mantém a atual e null remove."""

    nome_interno: str | None = None
    protocolo: str | None = None
    host: str | None = None
    porta: int | None = None
    usuario: str | None = None
    senha: str | None = None


class ProxyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome_interno: str
    protocolo: str
    host: str
    porta: int
    usuario: str | None
    senha: str | None
    status: str
    latencia_ms: float | None
    ip_publico: str | None
    tipo_ip: str | None = None
    provedor_ip: str | None = None
    ultimo_check_em: datetime | None
    ultimo_erro: str | None
    criado_em: datetime


# ---------- Contas ----------
_USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")


def _username_valido(v: str | None) -> str | None:
    """@ do Instagram: letras, números, ponto e _ (sem espaço). Aceita '@perfil'."""
    if v is None:
        return v
    v = v.strip().lstrip("@")
    if not _USERNAME_RE.match(v):
        raise ValueError(
            "usuário do Instagram inválido: use só letras, números, ponto e _ (sem espaços), ex.: perfil01"
        )
    return v


class AccountCreate(BaseModel):
    nome_interno: str
    username: str
    platform: str = "instagram"
    # senha em texto puro só nesta requisição — é criptografada antes de salvar
    # (ver security.encrypt_secret) e nunca é devolvida pela API.
    senha: str | None = None
    # cookie de sessão do navegador — alternativa à senha que contorna o fluxo
    # de login (senha/CAA) que o Instagram costuma responder com 429.
    sessionid: str | None = None
    proxy_id: int | None = None
    posts_por_hora: int | None = None
    posts_por_ciclo: int | None = None
    horas_por_ciclo: float | None = None
    horarios_selecionados: list[str] | None = None
    idioma: str | None = None
    janela_inicio: str | None = None
    janela_fim: str | None = None
    timezone: str | None = None
    caption_mode: str = "automatica"
    audio_mode: str = "nenhum"
    stories_enabled: bool = False



    _valida_username = field_validator("username")(classmethod(lambda cls, v: _username_valido(v)))

class AccountUpdate(BaseModel):
    nome_interno: str | None = None
    username: str | None = None
    status: str | None = None
    senha: str | None = None
    sessionid: str | None = None
    proxy_id: int | None = None
    posts_por_hora: int | None = None
    posts_por_ciclo: int | None = None
    horas_por_ciclo: float | None = None
    horarios_selecionados: list[str] | None = None
    idioma: str | None = None
    janela_inicio: str | None = None
    janela_fim: str | None = None
    timezone: str | None = None
    caption_mode: str | None = None
    audio_mode: str | None = None
    stories_enabled: bool | None = None
    ativa: bool | None = None
    automation_status: str | None = None
    session_data: str | None = None



    _valida_username = field_validator("username")(classmethod(lambda cls, v: _username_valido(v)))

class ConnectRequest(BaseModel):
    """Login real da conta — código de verificação opcional para 2FA/desafio."""

    verification_code: str | None = None


class ProxyOutBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome_interno: str
    status: str


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome_interno: str
    username: str
    platform: str
    status: str
    senha_configurada: bool
    sessionid_configurada: bool
    session_configurada: bool
    proxy_id: int | None
    posts_por_hora: int | None
    posts_por_ciclo: int | None
    horas_por_ciclo: float | None
    horarios_selecionados: list[str] | None
    idioma: str | None
    fingerprint_resumo: str | None
    janela_inicio: str | None
    janela_fim: str | None
    timezone: str | None
    caption_mode: str
    audio_mode: str
    stories_enabled: bool
    ativa: bool
    automation_status: str
    ultimo_acesso_em: datetime | None
    ultimo_post_em: datetime | None
    ultimo_erro: str | None
    ultimo_erro_em: datetime | None
    login_bloqueado_ate: datetime | None = None
    aprovacao_numero: str | None = None
    criado_em: datetime
    proxy: ProxyOutBase | None = None


class PublishingDefaultsUpdate(BaseModel):
    posts_por_hora: int
    janela_inicio: str
    janela_fim: str
    timezone: str
    posts_por_ciclo: int | None = None
    horas_por_ciclo: float | None = None
    horarios_selecionados: list[str] | None = None


class PublishingDefaultsOut(PublishingDefaultsUpdate):
    model_config = ConfigDict(from_attributes=True)


# ---------- Legendas ----------
class CaptionCreate(BaseModel):
    titulo: str
    texto: str
    account_id: int | None = None


class CaptionUpdate(BaseModel):
    titulo: str | None = None
    texto: str | None = None
    ativo: bool | None = None
    account_id: int | None = None


class CaptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    titulo: str
    texto: str
    ativo: bool
    account_id: int | None
    criado_em: datetime


# ---------- Áudios ----------
class AudioCreate(BaseModel):
    nome: str
    provider: str = "manual"
    platform: str = "instagram"
    external_id: str | None = None
    referencia: str | None = None
    popularidade: int | None = None


class AudioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    provider: str
    platform: str
    external_id: str | None
    referencia: str | None
    popularidade: int | None
    status: str
    coletado_em: datetime


# ---------- Stories ----------
class StoryFrameUpdate(BaseModel):
    media_id: int
    texto: str | None = None
    link: str | None = None


class StoryPlanUpdate(BaseModel):
    horario: str
    # texto/link/posição do link/texto extra do story inteiro (1 story = 1 texto, 1 link)
    texto: str | None = None
    link: str | None = None
    link_posicao: str | None = None  # 'superior' | 'meio' | 'inferior'
    # texto extra é INDEPENDENTE do texto principal: nunca concatenado, tem sua
    # PRÓPRIA posição, totalmente livre (fração da tela 0..1, arrastada no
    # preview) — não presa a topo/meio/baixo como o link.
    texto_extra: str | None = None
    texto_extra_x: float | None = None
    texto_extra_y: float | None = None
    frames: list[StoryFrameUpdate] = []


class StoryConfigUpdate(BaseModel):
    enabled: bool
    imagem_media_id: int | None = None
    texto: str | None = None
    link: str | None = None
    horario: str = "18:00"
    plans: list[StoryPlanUpdate] | None = None  # None = não mexer nos plans existentes


class StoryPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    horario: str
    ordem: int
    media_ids: list[int]
    texto: str | None
    link: str | None
    link_posicao: str | None
    texto_extra: str | None
    texto_extra_x: float | None
    texto_extra_y: float | None
    ultima_geracao_em: datetime | None


# ---------- Stories compartilhados (1 story -> várias contas) ----------
class SharedStoryUpdate(BaseModel):
    """Um story cadastrado UMA VEZ e postado em várias contas escolhidas — evita
    recadastrar o mesmo story conta por conta. Editar e salvar de novo atualiza
    o story em TODAS as contas-alvo de uma vez (fonte única, sem retrabalho)."""

    enabled: bool = True
    horario: str
    texto: str | None = None
    link: str | None = None
    link_posicao: str | None = None
    texto_extra: str | None = None
    texto_extra_x: float | None = None
    texto_extra_y: float | None = None
    account_ids: list[int] = []  # contas que vão receber este story
    frames: list[StoryFrameUpdate] = []


class SharedStoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    enabled: bool
    horario: str
    media_ids: list[int]
    texto: str | None
    link: str | None
    link_posicao: str | None
    texto_extra: str | None
    texto_extra_x: float | None
    texto_extra_y: float | None
    # conta -> quando foi gerado por último NESSA conta (None = nunca, nesta conta)
    account_ids: list[int]
    ultima_geracao_por_conta: dict[int, datetime | None]
    criado_em: datetime


class StoryHistoryOut(BaseModel):
    """Uma publicação de story de uma conta, com status e legenda — histórico."""

    id: int
    content_id: int
    status: str
    scheduled_at: datetime
    confirmado_em: datetime | None
    erro: str | None
    legenda: str | None
    link: str | None


class StoryConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    enabled: bool
    imagem_media_id: int | None
    texto: str | None
    link: str | None
    horario: str
    ultima_geracao_em: datetime | None
    plans: list[StoryPlanOut] = []


# ---------- Conteúdo / aprovação ----------
class ContentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    origem: str
    generated_video_id: int | None
    caminho: str
    duracao: float | None
    legenda: str | None
    link: str | None
    audio_id: int | None
    account_id: int | None
    approval_status: str
    schedule_mode: str
    scheduled_at: datetime | None
    criado_em: datetime


class ImportFromGeneratorRequest(BaseModel):
    generated_video_ids: list[int]
    auto_distribute: bool = True
    # Seleção manual de perfis: vazio/None = todas as contas elegíveis (padrão atual).
    # Quando preenchido, a distribuição continua uniforme, mas restrita às contas escolhidas.
    account_ids: list[int] | None = None
    # True = aprova direto (fluxo "Criar → aprovar na própria página"), pulando a fila de aprovação.
    approve: bool = False


class ApprovalAction(BaseModel):
    ids: list[int]


class ContentEdit(BaseModel):
    legenda: str | None = None
    account_id: int | None = None
    audio_id: int | None = None


class RescheduleRequest(BaseModel):
    scheduled_at: datetime


class PublicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    content_id: int
    account_id: int
    status: str
    tentativas: int
    scheduled_at: datetime
    iniciado_em: datetime | None
    confirmado_em: datetime | None
    falhou_em: datetime | None
    erro: str | None


class CalendarItem(BaseModel):
    publication_id: int
    content_id: int
    account_id: int
    account_username: str
    kind: str
    status: str
    scheduled_at: datetime
    caminho: str
    quando: datetime  # quando postou/falhou; senão, o horário marcado
    legenda: str | None = None
    erro: str | None = None
    parado: bool = False  # na fila, mas o perfil está desconectado/pausado
    tem_arquivo: bool = False  # False = vídeo já apagado (só resta a miniatura)
    views: int | None = None  # None = ainda não consultado
    curtidas: int | None = None
    views_em: datetime | None = None


class AccountErrorOut(BaseModel):
    account_id: int
    username: str
    erro: str
    em: datetime | None


class DashboardOut(BaseModel):
    aguardando_aprovacao: int
    aprovados: int
    agendados_hoje: int
    publicados_hoje: int
    falhas_hoje: int
    contas_ativas: int
    contas_total: int
    proxies_ativos: int
    proxies_inativos: int
    proxies_total: int
    stories_hoje: int
    stories_configuradas: int
    sessoes_validas: int
    sessoes_expiradas: int
    em_execucao: int
    retries: int
    ultimos_erros: list[AccountErrorOut]


class TimelineItem(BaseModel):
    horario: datetime
    account_username: str
    status: str
    kind: str


class LogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int | None
    publication_id: int | None
    nivel: str
    mensagem: str
    criado_em: datetime
