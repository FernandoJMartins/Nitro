"""Schemas de entrada/saída da API (Pydantic)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


# ---------- Auth ----------
class UserCreate(BaseModel):
    email: str
    senha: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    criado_em: datetime
    # SaaS
    is_admin: bool = False
    plano: str | None = None
    assinatura_status: str | None = None
    tem_acesso: bool = False
    recursos: dict | None = None  # limites/funções do plano efetivo (ver app/billing/plans.py)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ApiKeyCreate(BaseModel):
    nome: str = "Minha chave"


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    prefixo: str
    ativo: bool
    criado_em: datetime


class ApiKeyCreated(ApiKeyOut):
    chave: str  # a chave crua — mostrada só uma vez, na criação


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tipo: str
    folder_id: int | None
    nome_original: str
    caminho: str
    duracao: float | None
    tamanho_bytes: int
    metadados_removidos: bool
    is_trending: bool
    observacao: str | None
    criado_em: datetime


# ---------- Pastas ----------
class FolderCreate(BaseModel):
    nome: str


class FolderUpdate(BaseModel):
    nome: str


class FolderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    criado_em: datetime
    total: int = 0  # mídias na pasta
    capa_id: int | None = None  # mídia mais recente (miniatura da pasta)


# ---------- Tipos de frase ----------
class PhraseTypeCreate(BaseModel):
    nome: str
    descricao: str | None = None


class PhraseTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    descricao: str | None
    criado_em: datetime
    total: int = 0  # frases neste tipo


class PhraseTypeShareOut(BaseModel):
    """Retorno do compartilhamento: o slug para o outro usuário importar."""

    slug: str
    total_frases: int


class PhraseTypeImport(BaseModel):
    slug: str


# ---------- Frases ----------
class PhraseCreate(BaseModel):
    phrase_type_id: int
    texto: str


class PhraseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    phrase_type_id: int
    texto: str
    origem: str
    criado_em: datetime


# ---------- IA ----------
class AIGenerateRequest(BaseModel):
    phrase_type_id: int
    quantidade: int = 5
    instrucao_extra: str | None = None


class AIGenerateResponse(BaseModel):
    frases: list[str]
    modelo: str
    baseado_em: int  # quantas frases existentes serviram de exemplo


class PhraseImport(BaseModel):
    phrase_type_id: int
    texto: str


class PhraseImportOut(BaseModel):
    criadas: int
    repetidas: int


class PhraseBulkSave(BaseModel):
    phrase_type_id: int
    textos: list[str]
    origem: str = "ia"


# ---------- Geração em massa (Fase 5) ----------
class StripesConfig(BaseModel):
    """Parâmetros do tipo "persiana" (Diagonal Stripes). Ver video.STRIPES_DEFAULTS."""

    stripe_angle: float = 38.0          # graus em relação à horizontal (20–70)
    stripe_period: float = 48.0         # px em 1080 de largura (1 faixa A + 1 faixa B)
    stripe_density: float | None = None  # nº de pares na largura; se vier, substitui o período
    stripe_duty: float = 0.5            # fração ocupada pela faixa A (composto imagem+vídeo)
    video_opacity: float = 0.85
    light_band_brightness: float = 0.10
    light_band_saturation: float = 0.6
    mirror: bool = True
    stripe_offset: float = 0.0          # deslocamento das faixas (px)
    randomize: bool = False             # ângulo ±4°, período ±15% e offset sorteados por versão
    mute: bool = False                  # True = vídeo final sem áudio (nem original, nem música)
    blur: float = 0.0                   # blur leve (sigma px) só no vídeo; 0 = desligado


class BulkRequest(BaseModel):
    quantidade: int = 5
    base_media_ids: list[int]
    music_media_ids: list[int] = []
    # tipo de frase GLOBAL (fallback p/ vídeo simples). Cada tipo de vídeo pode ter o seu.
    phrase_type_id: int | None = None
    # tipo de frase POR tipo de vídeo, ex.: {"pause": 3, "imagem": 5, "final": 7}
    text_types: dict[str, int | None] = {}
    use_ia_texto: bool = False          # IA gera os textos no lugar da lista
    gerar_legenda_ia: bool = False      # legenda da postagem por IA (opcional)
    # duração é um RANGE: cada vídeo pega um valor aleatório entre min e max.
    duration_min: float = 5.0
    duration_max: float = 8.0
    # se a mídia base sorteada for um VÍDEO mais curto que a duração escolhida:
    # False (padrão) -> usa a duração natural do vídeo, SEM repetir (loop) para
    #                   completar o tempo mínimo (evita o "reinício" abrupto);
    # True            -> repete o vídeo em loop até atingir a duração escolhida
    #                   (comportamento antigo). Não afeta fotos (sempre "loopam"
    #                   como fundo estático, pois não têm duração própria).
    loop_video: bool = False
    # áudio ORIGINAL do vídeo de fundo (e do clipe final, se houver): True
    # mantém esse áudio; se também houver música escolhida, os dois são MIXADOS
    # juntos (nenhum substitui o outro). False (padrão) descarta o áudio original.
    keep_original_audio: bool = False

    # ---- Ordem de sorteio de cada pool: "random" (padrão) ou "sequential" ----
    # "sequential" percorre o pool na ordem enviada, um item por vídeo do lote
    # (dá a volta quando chega ao fim) — garante variedade mesmo em pools pequenos.
    order_base: str = "random"      # mídia base (vídeos/fotos)
    order_music: str = "random"     # músicas
    order_hot: str = "random"       # fotos hot (tipo "pause")
    order_overlay: str = "random"   # imagens estáticas (tipo "imagem")
    order_final: str = "random"     # clipes finais (tipo "final")
    order_text: str = "random"      # textos (frases), por tipo de frase usado
    order_stripes: str = "random"   # imagens de fundo da persiana (tipo "persiana")

    # ---- Tipos de vídeo (marque 1 ou vários — sorteado por vídeo) ----
    # subconjunto de: "pause" (flash hot) | "imagem" (imagem estática) | "final" (clipe final)
    #                | "texto" (apenas texto) | "persiana" (persiana diagonal)
    video_types: list[str] = []
    hot_media_ids: list[int] = []       # pool do tipo "pause"
    overlay_media_ids: list[int] = []   # pool do tipo "imagem"
    final_media_ids: list[int] = []     # pool do tipo "final"
    # tipo "persiana": imagens de fundo (opcional — vazio = 1º frame do próprio vídeo)
    stripes_media_ids: list[int] = []
    stripes: StripesConfig = StripesConfig()
    font_id: str | None = None          # fonte do texto (ver GET /videos/fonts)
    # tamanho da fonte (px) POR tipo de vídeo, ex.: {"pause": 64, "imagem": 80}
    font_sizes: dict[str, int] = {}

    # posições (centro do elemento) em fração da tela [0..1]. Definidas no preview 9:16.
    text_x: float = 0.5
    text_y: float = 0.72
    overlay_x: float = 0.5
    overlay_y: float = 0.22
    overlay_scale: float = 1.0  # multiplicador de tamanho da imagem estática

    # ---- Distorção de texto estilo "Fisheye" (Instagram Edits, opcional) ----
    # preset: "fisheye" | "curve" | "bulge" | "warp" | "wave" | "stretch"
    # None/ausente = sem distorção (comportamento antigo — vídeos existentes não mudam)
    text_fisheye: str | None = None

    # compatibilidade: versão antiga mandava só use_flash (equivale a video_types=["pause"])
    use_flash: bool = False


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    total: int
    concluidos: int
    erro: str | None
    criado_em: datetime


class GeneratedVideoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int | None
    caminho: str
    duracao: float
    texto: str | None
    legenda: str | None
    usou_flash: bool
    tipo_video: str | None = None
    criado_em: datetime


# ---------- Upscaling (utilitário) ----------
class UpscaleFromMediaRequest(BaseModel):
    media_ids: list[int]
    escala: int = 2  # 2 ou 4


class UpscaleJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    escala: int
    total: int
    concluidos: int
    erro: str | None
    criado_em: datetime


class UpscaledImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int | None
    caminho: str
    nome_original: str
    escala: int
    largura: int
    altura: int
    tamanho_bytes: int
    criado_em: datetime
