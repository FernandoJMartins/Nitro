// ---------- Auth / token ----------
const TOKEN_KEY = "nitro_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}
export function setToken(t: string) {
  localStorage.setItem(TOKEN_KEY, t);
}
export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const t = getToken();
  return t ? { ...extra, Authorization: `Bearer ${t}` } : extra;
}

async function jsonOrThrow(r: Response) {
  if (r.status === 401) {
    clearToken();
    window.dispatchEvent(new Event("nitro-unauth"));
  }
  // 402 = assinatura inativa ou limite do plano: o App recarrega o perfil
  // (se perdeu o acesso, mostra a tela de planos). A mensagem segue como erro normal.
  if (r.status === 402) {
    window.dispatchEvent(new Event("nitro-paywall"));
  }
  if (!r.ok) {
    const raw = await r.text();
    let detail: string | undefined;
    try {
      const d = JSON.parse(raw)?.detail;
      // erro de validação do FastAPI vem como lista de {loc, msg}
      detail = Array.isArray(d) ? d.map((x) => x?.msg ?? String(x)).join(" · ") : d;
    } catch {
      // corpo não é JSON
    }
    if (!detail && r.status >= 500) detail = "O servidor teve um problema. Tente de novo em alguns minutos.";
    throw new Error(detail || raw || "Erro");
  }
  return r.status === 204 ? null : r.json();
}

// GET/DELETE/POST json helpers já com auth
async function apiGetAsync(path: string) {
  return jsonOrThrow(await fetch(path, { headers: authHeaders() }));
}
async function apiSend(path: string, method: string, body?: unknown) {
  return jsonOrThrow(
    await fetch(path, {
      method,
      headers: authHeaders(body !== undefined ? { "Content-Type": "application/json" } : {}),
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  );
}

// ---------- Auth endpoints ----------
export interface PlanInfo {
  id: string;
  nome: string;
  preco_mensal: number;
  max_contas: number;
  videos_por_mes: number;
  max_por_lote: number;
  max_calendario: number;
  stories_por_dia: number;
  max_midias: number;
  armazenamento_gb: number;
  ia: boolean;
  upscale: boolean;
  stories_compartilhados: boolean;
  api_keys: boolean;
}

export interface UserOut {
  id: number;
  email: string;
  criado_em: string;
  is_admin: boolean;
  plano: string | null;
  assinatura_status: string | null;
  tem_acesso: boolean;
  recursos: PlanInfo | null;
}

export async function register(email: string, senha: string): Promise<void> {
  const data = await jsonOrThrow(
    await fetch("/api/v1/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, senha }),
    })
  );
  setToken(data.access_token);
}

export async function login(email: string, senha: string): Promise<void> {
  const data = await jsonOrThrow(
    await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, senha }),
    })
  );
  setToken(data.access_token);
}

export function me(): Promise<UserOut> {
  return apiGetAsync("/api/v1/auth/me");
}

// ---------- Planos / assinatura (Stripe) ----------
export interface Usage {
  videos_mes: number;
  contas: number;
  calendario: number;
  stories_hoje: number;
  midias: number;
  armazenamento_bytes: number;
}
export interface BillingMe {
  is_admin: boolean;
  plano: string | null;
  assinatura_status: string | null;
  periodo_fim: string | null;
  acesso_manual_ate: string | null;
  tem_acesso: boolean;
  recursos: PlanInfo | null;
  uso: Usage;
  pagamento_configurado: boolean;
}
export function listPlans(): Promise<PlanInfo[]> {
  return apiGetAsync("/api/v1/billing/plans");
}
export function billingMe(): Promise<BillingMe> {
  return apiGetAsync("/api/v1/billing/me");
}
export function startCheckout(plano: string): Promise<{ url: string }> {
  return apiSend("/api/v1/billing/checkout", "POST", { plano });
}
export function openPortal(): Promise<{ url: string }> {
  return apiSend("/api/v1/billing/portal", "POST");
}

// ---------- Admin ----------
export interface AdminUser {
  id: number;
  email: string;
  criado_em: string;
  is_admin: boolean;
  plano: string | null;
  assinatura_status: string | null;
  periodo_fim: string | null;
  acesso_manual_ate: string | null;
  bloqueado: boolean;
  tem_acesso: boolean;
  uso: Usage;
}
export type Nivel = "ok" | "atencao" | "critico";
export interface LoginCanary {
  em: string;
  biblioteca: string | null;
  rota: string;
  resultado: "ok" | "bloqueado" | "inconclusivo" | "erro";
  detalhe?: string;
}

export interface SystemStatus {
  gerado_em: string;
  alertas: { nivel: Nivel; mensagem: string }[];
  servidor: {
    disco: { total: number; usado: number; livre: number; nivel: Nivel };
    memoria: { total: number; usado: number; nivel: Nivel };
    swap: { total: number; usado: number };
    cpu: { nucleos: number; load1: number; load5: number; load15: number; nivel: Nivel };
    uptime_servidor_s: number | null;
    uptime_app_s: number;
  };
  banco: { ok: boolean; latencia_ms: number | null; tamanho: number | null; erro: string | null };
  agendador: {
    ok: boolean;
    ultimo_ciclo_em: string | null;
    segundos_desde_ultimo: number | null;
    ciclos: number;
    ultimo_erro: string | null;
    ultimo_erro_em: string | null;
  };
  retencao: { ultima_execucao_em: string | null; removidos: number; dias: number };
  instagram?: {
    biblioteca: {
      instalada?: string | null;
      em_uso_desde?: string | null;
      anterior?: string | null;
      ultima?: string | null;
      ultima_url?: string | null;
      desatualizada?: boolean;
      verificado_em?: string | null;
      erro?: string | null;
    };
    logins: { bloqueadas_24h?: number; logins_ok_24h?: number };
    canario?: LoginCanary | null;
    candidata?: {
      versao: string;
      passou: boolean;
      etapa_falhou: string | null;
      resumo: string;
      testado_em: string;
    } | null;
  };
  avisos?: {
    telegram_configurado: boolean;
    instancia: string;
    ultimo_envio_em: string | null;
    ultimo_erro: string | null;
    verificado_em: string | null;
  };
  publicacoes: {
    ultimas_24h: Record<string, number>;
    pendentes: number;
    atrasadas: number;
    contas_com_erro_24h: number;
    erros_recentes: { em: string; conta_id: number | null; mensagem: string }[];
  };
  negocio: {
    usuarios: number;
    novos_7d: number;
    pagantes: number;
    cortesia: number;
    sem_acesso: number;
    por_plano: Record<string, number>;
    mrr: number;
    videos_gerados_mes: number;
    midias: number;
    videos_guardados: number;
    contas_instagram: number;
  };
}
export function adminSystem(): Promise<SystemStatus> {
  return apiGetAsync("/api/v1/admin/system");
}
export function adminRunCanary(): Promise<LoginCanary> {
  return apiSend("/api/v1/admin/instagram/canary", "POST");
}
export function adminNotifyTest(): Promise<{ ok: boolean }> {
  return apiSend("/api/v1/admin/notify-test", "POST");
}
export function adminListUsers(): Promise<AdminUser[]> {
  return apiGetAsync("/api/v1/admin/users");
}
export function adminUpdateUser(
  id: number,
  body: { plano?: string; dias_acesso_manual?: number; bloqueado?: boolean }
): Promise<AdminUser> {
  return apiSend(`/api/v1/admin/users/${id}`, "PATCH", body);
}

// ---------- API keys ----------
export interface ApiKey {
  id: number;
  nome: string;
  prefixo: string;
  ativo: boolean;
  criado_em: string;
}
export interface ApiKeyCreated extends ApiKey {
  chave: string;
}

export function listKeys(): Promise<ApiKey[]> {
  return apiGetAsync("/api/v1/keys");
}
export function createKey(nome: string): Promise<ApiKeyCreated> {
  return apiSend("/api/v1/keys", "POST", { nome });
}
export function deleteKey(id: number): Promise<void> {
  return apiSend(`/api/v1/keys/${id}`, "DELETE");
}

// ---------- Mídias ----------
export type MediaType = "video" | "photo" | "photo_hot" | "overlay" | "final_clip" | "music";

export interface Media {
  id: number;
  tipo: MediaType;
  folder_id: number | null;
  nome_original: string;
  caminho: string;
  duracao: number | null;
  tamanho_bytes: number;
  metadados_removidos: boolean;
  is_trending: boolean;
  observacao: string | null;
  criado_em: string;
}

export interface Folder {
  id: number;
  nome: string;
  criado_em: string;
  total: number;
  capa_id: number | null;
}

const BASE = "/api/v1/media";

// folder: número = pasta específica; "none" = sem pasta; undefined = todas
export function listMedia(tipo: MediaType, folder?: number | "none"): Promise<Media[]> {
  let q = `?tipo=${tipo}`;
  if (folder === "none") q += "&sem_pasta=true";
  else if (typeof folder === "number") q += `&folder_id=${folder}`;
  return apiGetAsync(`${BASE}${q}`);
}

// limite por arquivo — o backend também recusa (413) acima disso
export const MAX_UPLOAD_MB = 50;
function checaTamanho(files: File[]) {
  const grande = files.find((f) => f.size > MAX_UPLOAD_MB * 1024 * 1024);
  if (grande) throw new Error(`O arquivo "${grande.name}" passa do limite de ${MAX_UPLOAD_MB} MB.`);
}

export async function uploadMedia(tipo: MediaType, file: File, folderId?: number | null): Promise<Media> {
  checaTamanho([file]);
  const form = new FormData();
  form.append("file", file);
  const q = folderId ? `?folder_id=${folderId}` : "";
  const r = await fetch(`${BASE}/${tipo}${q}`, { method: "POST", headers: authHeaders(), body: form });
  return jsonOrThrow(r);
}

export function importMusicLink(url: string, isTrending = false): Promise<Media> {
  return apiSend(`${BASE}/music/importar-link`, "POST", { url, is_trending: isTrending });
}

export function moveMedia(id: number, folderId: number | null): Promise<Media> {
  return apiSend(`${BASE}/${id}/folder`, "PATCH", { folder_id: folderId });
}

// ---------- Pastas (guardam vídeo+foto+foto hot; música é universal) ----------
export function listFolders(): Promise<Folder[]> {
  return apiGetAsync(`/api/v1/folders`);
}
export function createFolder(nome: string): Promise<Folder> {
  return apiSend(`/api/v1/folders`, "POST", { nome });
}
export function renameFolder(id: number, nome: string): Promise<Folder> {
  return apiSend(`/api/v1/folders/${id}`, "PATCH", { nome });
}
export function deleteFolder(id: number): Promise<void> {
  return apiSend(`/api/v1/folders/${id}`, "DELETE");
}

export function deleteMedia(id: number): Promise<void> {
  return apiSend(`${BASE}/${id}`, "DELETE");
}

export function downloadUrl(id: number): string {
  return `${BASE}/${id}/download?token=${getToken() ?? ""}`;
}

// ---------- Frases ----------
const V1 = "/api/v1";

export interface PhraseType {
  id: number;
  nome: string;
  descricao: string | null;
  criado_em: string;
  total: number;
}
export interface Phrase {
  id: number;
  phrase_type_id: number;
  texto: string;
  origem: "manual" | "ia";
  criado_em: string;
}

export function listPhraseTypes(): Promise<PhraseType[]> {
  return apiGetAsync(`${V1}/phrase-types`);
}
export function createPhraseType(nome: string, descricao?: string): Promise<PhraseType> {
  return apiSend(`${V1}/phrase-types`, "POST", { nome, descricao });
}
export function deletePhraseType(id: number): Promise<void> {
  return apiSend(`${V1}/phrase-types/${id}`, "DELETE");
}
export interface PhraseTypeShare {
  slug: string;
  total_frases: number;
}
export function sharePhraseType(id: number): Promise<PhraseTypeShare> {
  return apiSend(`${V1}/phrase-types/${id}/share`, "POST");
}
export function importPhraseType(slug: string): Promise<PhraseType> {
  return apiSend(`${V1}/phrase-types/import`, "POST", { slug });
}
export function listPhrases(tipoId: number): Promise<Phrase[]> {
  return apiGetAsync(`${V1}/phrases?tipo_id=${tipoId}`);
}
export function createPhrase(phrase_type_id: number, texto: string): Promise<Phrase> {
  return apiSend(`${V1}/phrases`, "POST", { phrase_type_id, texto });
}
export function deletePhrase(id: number): Promise<void> {
  return apiSend(`${V1}/phrases/${id}`, "DELETE");
}

export interface AIResult {
  frases: string[];
  modelo: string;
  baseado_em: number;
}
export function generateAI(phrase_type_id: number, quantidade: number, instrucao_extra?: string): Promise<AIResult> {
  return apiSend(`${V1}/phrases/ai`, "POST", { phrase_type_id, quantidade, instrucao_extra });
}
// Várias frases coladas de uma vez: separadas por ";" ou uma por linha.
export function importPhrases(phrase_type_id: number, texto: string): Promise<{ criadas: number; repetidas: number }> {
  return apiSend(`${V1}/phrases/import`, "POST", { phrase_type_id, texto });
}
export function bulkSavePhrases(phrase_type_id: number, textos: string[]): Promise<Phrase[]> {
  return apiSend(`${V1}/phrases/bulk-save`, "POST", { phrase_type_id, textos, origem: "ia" });
}

// ---------- Geração ----------
export interface GenerateBody {
  base_media_id: number;
  phrase_id?: number | null;
  music_media_id?: number | null;
  duration: number;
  use_flash: boolean;
  hot_media_id?: number | null;
  flash_at?: number | null;
}
export interface GenerateResult {
  id: string;
  url: string;
  duration: number;
  used_flash: boolean;
}
export function generateVideo(body: GenerateBody): Promise<GenerateResult> {
  return apiSend(`${V1}/videos/generate`, "POST", body);
}

export type VideoType = "pause" | "imagem" | "final" | "texto" | "persiana";

// Parâmetros do tipo "persiana" (Diagonal Stripes) — espelha StripesConfig do backend.
export interface StripesConfig {
  stripe_angle: number;          // graus em relação à horizontal (20–70)
  stripe_period: number;         // px em 1080 de largura (1 faixa A + 1 faixa B)
  stripe_density: number | null; // nº de pares na largura; se vier, substitui o período
  stripe_duty: number;           // fração ocupada pela faixa A (imagem+vídeo)
  video_opacity: number;
  light_band_brightness: number;
  light_band_saturation: number;
  mirror: boolean;
  stripe_offset: number;         // deslocamento das faixas (px)
  randomize: boolean;            // ângulo ±4°, período ±15% e offset sorteados por versão
  mute: boolean;                 // true = vídeo final sem áudio (nem original, nem música)
  blur: number;                  // blur leve (sigma px) só no vídeo; 0 = desligado
}
export const STRIPES_DEFAULTS: StripesConfig = {
  stripe_angle: 38,
  stripe_period: 48,
  stripe_density: null,
  stripe_duty: 0.5,
  video_opacity: 0.85,
  light_band_brightness: 0.1,
  light_band_saturation: 0.6,
  mirror: true,
  stripe_offset: 0,
  randomize: false,
  mute: false,
  blur: 0,
};
// ordem de sorteio de um pool: aleatório (padrão) ou sequencial (round-robin,
// dá a volta quando chega ao fim — garante variedade em pools pequenos).
export type PoolOrder = "random" | "sequential";

export interface BulkBody {
  quantidade: number;
  base_media_ids: number[];
  music_media_ids: number[];
  phrase_type_id: number | null;                 // fallback global (vídeo simples)
  text_types: Record<string, number | null>;     // tipo de frase por tipo de vídeo
  use_ia_texto: boolean;
  gerar_legenda_ia: boolean;
  duration_min: number;
  duration_max: number;
  // vídeo de fundo mais curto que a duração escolhida: false (padrão) usa a
  // duração natural dele (sem repetir); true repete em loop até completar.
  loop_video: boolean;
  // áudio ORIGINAL do vídeo de fundo (e do clipe final, se houver): true (padrão)
  // mantém esse áudio — se também houver música, os dois são MIXADOS juntos.
  // false descarta o áudio original (sem música = mudo; com música = só ela).
  keep_original_audio: boolean;
  // ordem de sorteio de cada pool (ver PoolOrder)
  order_base: PoolOrder;
  order_music: PoolOrder;
  order_hot: PoolOrder;
  order_overlay: PoolOrder;
  order_final: PoolOrder;
  order_text: PoolOrder;
  // tipos de vídeo (marque 1 ou vários — sorteado por vídeo)
  video_types: VideoType[];
  hot_media_ids: number[];
  overlay_media_ids: number[];
  final_media_ids: number[];
  font_id: string | null;
  font_sizes: Record<string, number>;             // tamanho da fonte (px) por tipo de vídeo
  // posições (centro do elemento) em fração da tela [0..1], vindas do preview 9:16
  text_x: number;
  text_y: number;
  overlay_x: number;
  overlay_y: number;
  overlay_scale: number; // multiplicador de tamanho da imagem estática
  text_fisheye: string | null;                    // preset "fisheye"/"curve"/... ou null (sem distorção)
  // tipo "persiana": imagens de fundo (vazio = 1º frame do vídeo) + parâmetros
  stripes_media_ids: number[];
  order_stripes: PoolOrder;
  stripes: StripesConfig;
}

export interface Font {
  id: string;
  nome: string;
  origem: "sistema" | "arquivo";
  css: string; // família aproximada para renderizar no navegador
}
export function listFonts(): Promise<Font[]> {
  return apiGetAsync(`${V1}/videos/fonts`);
}
// arquivo real (.ttf/.otf) resolvido para a fonte — usado para carregar a MESMA
// fonte do vídeo no preview (via FontFace), em vez de um nome CSS aproximado que
// pode nem existir no sistema operacional de quem está editando.
export function fontFileUrl(id: string): string {
  return `${V1}/videos/fonts/${encodeURIComponent(id)}/file?token=${getToken() ?? ""}`;
}
export interface Job {
  id: number;
  status: "fila" | "processando" | "concluido" | "erro";
  total: number;
  concluidos: number;
  erro: string | null;
  criado_em: string;
}
export interface GeneratedVideo {
  id: number;
  job_id: number | null;
  caminho: string;
  duracao: number;
  texto: string | null;
  legenda: string | null;
  usou_flash: boolean;
  tipo_video: string | null;
  criado_em: string;
}

export function bulkGenerate(body: BulkBody): Promise<Job> {
  return apiSend(`${V1}/videos/bulk`, "POST", body);
}
// Um frame PNG da persiana (antes de renderizar o lote). Devolve um object URL —
// quem chama deve liberar com URL.revokeObjectURL quando trocar/desmontar.
export async function stripesPreview(body: {
  base_media_id: number;
  bg_media_id: number | null;
  stripes: StripesConfig;
}): Promise<string> {
  const r = await fetch(`${V1}/videos/stripes/preview`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!r.ok) await jsonOrThrow(r);
  return URL.createObjectURL(await r.blob());
}
export function getJob(id: number): Promise<Job> {
  return apiGetAsync(`${V1}/videos/jobs/${id}`);
}
export function getHistory(jobId?: number): Promise<GeneratedVideo[]> {
  return apiGetAsync(`${V1}/videos/history${jobId != null ? `?job_id=${jobId}` : ""}`);
}
export function videoDownloadUrl(id: number): string {
  return `${V1}/videos/${id}/download?token=${getToken() ?? ""}`;
}
export function deleteVideos(ids: number[]): Promise<{ removidos: number }> {
  return apiSend(`${V1}/videos/history/delete`, "POST", { ids });
}

export function videoZipUrl(ids: number[]): string {
  return `${V1}/videos/history/zip?ids=${ids.join(",")}&token=${getToken() ?? ""}`;
}

// Dispara o download do ZIP com um link direto (GET), no mesmo gesto do clique —
// assim o navegador não bloqueia como acontece com download via fetch/blob.
export function downloadVideoZip(ids: number[], nome = "videos.zip"): void {
  const a = document.createElement("a");
  a.href = videoZipUrl(ids);
  a.download = nome;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ---------- Upscaling (utilitário) ----------
export type Escala = 2 | 4;

export interface UpscaleJob {
  id: number;
  status: "fila" | "processando" | "concluido" | "erro";
  escala: number;
  total: number;
  concluidos: number;
  erro: string | null;
  criado_em: string;
}

export interface UpscaledImage {
  id: number;
  job_id: number | null;
  caminho: string;
  nome_original: string;
  escala: number;
  largura: number;
  altura: number;
  tamanho_bytes: number;
  criado_em: string;
}

export async function upscaleUpload(files: File[], escala: Escala): Promise<UpscaleJob> {
  checaTamanho(files);
  const form = new FormData();
  for (const f of files) form.append("files", f);
  const r = await fetch(`${V1}/upscale/upload?escala=${escala}`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  return jsonOrThrow(r);
}

export function upscaleFromMedia(media_ids: number[], escala: Escala): Promise<UpscaleJob> {
  return apiSend(`${V1}/upscale/from-media`, "POST", { media_ids, escala });
}

export function getUpscaleJob(id: number): Promise<UpscaleJob> {
  return apiGetAsync(`${V1}/upscale/jobs/${id}`);
}

export function getUpscaleHistory(jobId?: number): Promise<UpscaledImage[]> {
  return apiGetAsync(`${V1}/upscale/history${jobId != null ? `?job_id=${jobId}` : ""}`);
}

export function upscaledDownloadUrl(id: number): string {
  return `${V1}/upscale/${id}/download?token=${getToken() ?? ""}`;
}

export function deleteUpscaled(ids: number[]): Promise<{ removidos: number }> {
  return apiSend(`${V1}/upscale/history/delete`, "POST", { ids });
}

export function upscaleZipUrl(ids: number[]): string {
  return `${V1}/upscale/history/zip?ids=${ids.join(",")}&token=${getToken() ?? ""}`;
}

// Dispara o download do ZIP com um link direto (GET), no mesmo gesto do clique —
// assim o navegador não bloqueia como acontece com download via fetch/blob.
export function downloadUpscaleZip(ids: number[], nome = "upscaled.zip"): void {
  const a = document.createElement("a");
  a.href = upscaleZipUrl(ids);
  a.download = nome;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ---------- Publicação (multicontas) ----------
const PUB = `${V1}/publishing`;

export interface Proxy {
  id: number;
  nome_interno: string;
  protocolo: string;
  host: string;
  porta: number;
  usuario: string | null;
  senha: string | null;
  status: "verde" | "amarelo" | "vermelho" | "cinza";
  latencia_ms: number | null;
  ip_publico: string | null;
  tipo_ip?: "residencial" | "movel" | "datacenter" | "desconhecido" | null;
  provedor_ip?: string | null;
  ultimo_check_em: string | null;
  ultimo_erro: string | null;
  criado_em: string;
}

export function listProxies(): Promise<Proxy[]> {
  return apiGetAsync(`${PUB}/proxies`);
}
export function createProxy(body: {
  nome_interno?: string;
  host: string;
  porta: number;
  protocolo?: string;
  usuario?: string;
  senha?: string;
}): Promise<Proxy> {
  return apiSend(`${PUB}/proxies`, "POST", body);
}
export function updateProxy(
  id: number,
  body: {
    nome_interno?: string;
    protocolo?: string;
    host?: string;
    porta?: number;
    usuario?: string | null;
    senha?: string | null;
  }
): Promise<Proxy> {
  return apiSend(`${PUB}/proxies/${id}`, "PATCH", body);
}
export function deleteProxy(id: number): Promise<void> {
  return apiSend(`${PUB}/proxies/${id}`, "DELETE");
}
export function checkProxy(id: number): Promise<Proxy> {
  return apiSend(`${PUB}/proxies/${id}/check`, "POST");
}

export type AccountStatus = "rascunho" | "conectando" | "aprovacao" | "pronta" | "pausada" | "erro";

export interface PubAccount {
  id: number;
  nome_interno: string;
  username: string;
  platform: string;
  status: AccountStatus;
  senha_configurada: boolean;
  sessionid_configurada: boolean;
  session_configurada: boolean;
  proxy_id: number | null;
  posts_por_hora: number | null;
  posts_por_ciclo: number | null;
  horas_por_ciclo: number | null;
  horarios_selecionados: string[] | null;
  idioma: string | null;
  fingerprint_resumo: string | null;
  janela_inicio: string | null;
  janela_fim: string | null;
  timezone: string | null;
  caption_mode: "manual" | "automatica";
  audio_mode: "manual" | "automatica" | "nenhum";
  stories_enabled: boolean;
  ativa: boolean;
  automation_status: "ociosa" | "pausada" | "erro";
  ultimo_acesso_em: string | null;
  ultimo_post_em: string | null;
  ultimo_erro: string | null;
  login_bloqueado_ate?: string | null;
  // login esperando o dono tocar neste número no celular ("é você?")
  aprovacao_numero?: string | null;
  criado_em: string;
  proxy: { id: number; nome_interno: string; status: string } | null;
}

export interface AccountBody {
  nome_interno: string;
  username: string;
  platform?: string;
  // texto puro só na ida — o backend criptografa antes de salvar e nunca devolve.
  senha?: string;
  // cookie de sessão do navegador — contorna o fluxo de login (senha/CAA) que leva 429.
  sessionid?: string;
  proxy_id?: number | null;
  posts_por_hora?: number | null;
  posts_por_ciclo?: number | null;
  horas_por_ciclo?: number | null;
  horarios_selecionados?: string[] | null;
  idioma?: string | null;
  janela_inicio?: string | null;
  janela_fim?: string | null;
  timezone?: string | null;
  caption_mode?: "manual" | "automatica";
  audio_mode?: "manual" | "automatica" | "nenhum";
  stories_enabled?: boolean;
  ativa?: boolean;
}

export function listAccounts(): Promise<PubAccount[]> {
  return apiGetAsync(`${PUB}/accounts`);
}
export function connectAccount(id: number, verificationCode?: string): Promise<PubAccount> {
  return apiSend(`${PUB}/accounts/${id}/connect`, "POST", verificationCode ? { verification_code: verificationCode } : {});
}
export function checkAccountApproval(
  id: number,
): Promise<{ status: "aguardando" | "aprovado" | "expirado"; numero?: string | null }> {
  return apiSend(`${PUB}/accounts/${id}/approval`, "POST");
}
export function verifyAccountSession(id: number): Promise<{ valida: boolean; motivo: string | null }> {
  return apiSend(`${PUB}/accounts/${id}/verify-session`, "POST");
}
export function createAccount(body: AccountBody): Promise<PubAccount> {
  return apiSend(`${PUB}/accounts`, "POST", body);
}
export function updateAccount(id: number, body: Partial<AccountBody>): Promise<PubAccount> {
  return apiSend(`${PUB}/accounts/${id}`, "PATCH", body);
}
export function deleteAccount(id: number): Promise<void> {
  return apiSend(`${PUB}/accounts/${id}`, "DELETE");
}
export function markAccountReady(id: number): Promise<PubAccount> {
  return apiSend(`${PUB}/accounts/${id}/ready`, "POST");
}
export function pauseAccount(id: number): Promise<PubAccount> {
  return apiSend(`${PUB}/accounts/${id}/pause`, "POST");
}
export function resumeAccount(id: number): Promise<PubAccount> {
  return apiSend(`${PUB}/accounts/${id}/resume`, "POST");
}
export function regenerateFingerprint(id: number): Promise<PubAccount> {
  return apiSend(`${PUB}/accounts/${id}/fingerprint`, "POST");
}

export interface PublishingDefaults {
  posts_por_hora: number;
  posts_por_ciclo: number;
  horas_por_ciclo: number;
  horarios_selecionados: string[] | null;
  janela_inicio: string;
  janela_fim: string;
  timezone: string;
}
export function getPublishingDefaults(): Promise<PublishingDefaults> {
  return apiGetAsync(`${PUB}/defaults`);
}
export function updatePublishingDefaults(body: PublishingDefaults): Promise<PublishingDefaults> {
  return apiSend(`${PUB}/defaults`, "PUT", body);
}

export interface CaptionTemplate {
  id: number;
  titulo: string;
  texto: string;
  ativo: boolean;
  account_id: number | null;
  criado_em: string;
}
export function listCaptions(): Promise<CaptionTemplate[]> {
  return apiGetAsync(`${PUB}/captions`);
}
export function createCaption(titulo: string, texto: string, account_id?: number | null): Promise<CaptionTemplate> {
  return apiSend(`${PUB}/captions`, "POST", { titulo, texto, account_id: account_id ?? null });
}
export function updateCaption(id: number, body: Partial<{ titulo: string; texto: string; ativo: boolean }>): Promise<CaptionTemplate> {
  return apiSend(`${PUB}/captions/${id}`, "PATCH", body);
}
export function deleteCaption(id: number): Promise<void> {
  return apiSend(`${PUB}/captions/${id}`, "DELETE");
}

export interface StoryConfig {
  id: number;
  account_id: number;
  enabled: boolean;
  imagem_media_id: number | null;
  texto: string | null;
  link: string | null;
  horario: string;
  ultima_geracao_em: string | null;
  plans: StoryPlanOut[];
}
export interface StoryPlanOut {
  id: number;
  horario: string;
  ordem: number;
  media_ids: number[];
  texto: string | null;
  link: string | null;
  link_posicao: string | null;
  texto_extra: string | null;
  texto_extra_x: number | null;
  texto_extra_y: number | null;
  ultima_geracao_em: string | null;
}
export function getStoryConfig(accountId: number): Promise<StoryConfig> {
  return apiGetAsync(`${PUB}/accounts/${accountId}/story-config`);
}

export interface StoryHistory {
  id: number;
  content_id: number;
  status: string;
  scheduled_at: string;
  confirmado_em: string | null;
  erro: string | null;
  legenda: string | null;
  link: string | null;
}
export function listStoryHistory(accountId: number, limit = 50): Promise<StoryHistory[]> {
  return apiGetAsync(`${PUB}/accounts/${accountId}/stories?limit=${limit}`);
}
export function postStoryNow(accountId: number, planId: number): Promise<StoryHistory> {
  return apiSend(`${PUB}/accounts/${accountId}/stories/${planId}/post-now`, "POST");
}
export function updateStoryConfig(
  accountId: number,
  body: {
    enabled: boolean;
    imagem_media_id?: number | null;
    texto?: string | null;
    link?: string | null;
    horario?: string;
    plans?: {
      horario: string;
      texto?: string | null;
      link?: string | null;
      link_posicao?: string | null;
      texto_extra?: string | null;
      texto_extra_x?: number | null;
      texto_extra_y?: number | null;
      frames: { media_id: number; texto?: string | null; link?: string | null }[];
    }[];
  }
): Promise<StoryConfig> {
  return apiSend(`${PUB}/accounts/${accountId}/story-config`, "PUT", body);
}

// ---------- Stories compartilhados (1 story -> várias contas, evita retrabalho) ----------
export interface SharedStoryBody {
  enabled: boolean;
  horario: string;
  texto?: string | null;
  link?: string | null;
  link_posicao?: string | null;
  texto_extra?: string | null;
  texto_extra_x?: number | null;
  texto_extra_y?: number | null;
  account_ids: number[];
  frames: { media_id: number }[];
}
export interface SharedStoryOut {
  id: number;
  enabled: boolean;
  horario: string;
  media_ids: number[];
  texto: string | null;
  link: string | null;
  link_posicao: string | null;
  texto_extra: string | null;
  texto_extra_x: number | null;
  texto_extra_y: number | null;
  account_ids: number[];
  ultima_geracao_por_conta: Record<number, string | null>;
  criado_em: string;
}
export function listSharedStories(): Promise<SharedStoryOut[]> {
  return apiGetAsync(`${PUB}/shared-stories`);
}
export function createSharedStory(body: SharedStoryBody): Promise<SharedStoryOut> {
  return apiSend(`${PUB}/shared-stories`, "POST", body);
}
export function updateSharedStory(id: number, body: SharedStoryBody): Promise<SharedStoryOut> {
  return apiSend(`${PUB}/shared-stories/${id}`, "PATCH", body);
}
export function deleteSharedStory(id: number): Promise<void> {
  return apiSend(`${PUB}/shared-stories/${id}`, "DELETE");
}
export function postSharedStoryNow(id: number): Promise<StoryHistory[]> {
  return apiSend(`${PUB}/shared-stories/${id}/post-now`, "POST");
}

export type ApprovalStatus = "pendente" | "aprovado" | "rejeitado";

export interface PubContent {
  id: number;
  kind: "reel" | "story";
  origem: "manual" | "gerador";
  generated_video_id: number | null;
  caminho: string;
  duracao: number | null;
  legenda: string | null;
  audio_id: number | null;
  account_id: number | null;
  approval_status: ApprovalStatus;
  schedule_mode: "automatico" | "especifico";
  scheduled_at: string | null;
  criado_em: string;
}

export interface ImportableVideo {
  id: number;
  job_id: number | null;
  caminho: string;
  duracao: number | null;
  legenda: string | null;
  criado_em: string;
}

export function listImportable(): Promise<ImportableVideo[]> {
  return apiGetAsync(`${PUB}/content/importable`);
}
export function importFromGenerator(
  generated_video_ids: number[],
  opts:
    | boolean
    | { auto_distribute?: boolean; account_ids?: number[] | null; approve?: boolean } = {}
): Promise<PubContent[]> {
  const o = typeof opts === "boolean" ? { auto_distribute: opts } : opts;
  return apiSend(`${PUB}/content`, "POST", {
    generated_video_ids,
    auto_distribute: o.auto_distribute ?? true,
    account_ids: o.account_ids ?? null,
    approve: o.approve ?? false,
  });
}
/** Conta apta a receber conteúdo: conectada, ativa e com automação liberada. */
export function isEligibleAccount(a: PubAccount): boolean {
  return a.ativa && a.status === "pronta" && a.automation_status !== "pausada";
}
export function listContent(approval_status?: ApprovalStatus): Promise<PubContent[]> {
  const q = approval_status ? `?approval_status=${approval_status}` : "";
  return apiGetAsync(`${PUB}/content${q}`);
}
export function editContent(
  id: number,
  body: Partial<{ legenda: string | null; account_id: number | null; audio_id: number | null }>
): Promise<PubContent> {
  return apiSend(`${PUB}/content/${id}`, "PATCH", body);
}
export function approveContent(ids: number[]): Promise<PubContent[]> {
  return apiSend(`${PUB}/content/approve`, "POST", { ids });
}
export function rejectContent(ids: number[]): Promise<PubContent[]> {
  return apiSend(`${PUB}/content/reject`, "POST", { ids });
}
export function approveAllContent(): Promise<{ aprovados: number }> {
  return apiSend(`${PUB}/content/approve-all`, "POST");
}
export function rejectAllContent(): Promise<{ rejeitados: number }> {
  return apiSend(`${PUB}/content/reject-all`, "POST");
}
export function redistributeContent(id: number): Promise<PubContent> {
  return apiSend(`${PUB}/content/${id}/redistribute`, "POST");
}
export function scheduleContent(id: number, scheduled_at: string): Promise<PubPublication> {
  return apiSend(`${PUB}/content/${id}/schedule`, "POST", { scheduled_at });
}

export type PublicationStatus =
  | "PENDING"
  | "UPLOADING"
  | "PROCESSING"
  | "PUBLISHED"
  | "FAILED"
  | "RETRYING"
  | "CANCELLED";

export interface PubPublication {
  id: number;
  content_id: number;
  account_id: number;
  status: PublicationStatus;
  tentativas: number;
  scheduled_at: string;
  iniciado_em: string | null;
  confirmado_em: string | null;
  falhou_em: string | null;
  erro: string | null;
}

export interface CalendarItem {
  publication_id: number;
  content_id: number;
  account_id: number;
  account_username: string;
  kind: "reel" | "story";
  status: PublicationStatus;
  scheduled_at: string;
  caminho: string;
  quando: string;
  legenda: string | null;
  erro: string | null;
  /** na fila, mas o perfil está desconectado ou pausado */
  parado: boolean;
  /** false = o vídeo já foi apagado; só resta a miniatura */
  tem_arquivo: boolean;
  /** número da última consulta diária; null = ainda não consultado */
  views: number | null;
  curtidas: number | null;
  views_em: string | null;
}

export interface Overview {
  hoje: { postados: number; falhas: number; na_fila: number };
  por_dia: { dia: string; postados: number; falhas: number }[];
  calor: number[][]; // [0 = segunda][hora]
  por_conta: { username: string; postados: number; falhas: number }[];
  motivos: { motivo: string; total: number }[];
  atencao: { account_id: number; username: string; motivo: string }[];
  proximos: CalendarItem[];
  contas: number;
  views: {
    total: number;
    videos: number;
    atualizado_em: string | null;
    top: CalendarItem[]; // até 5, do mais visto para o menos
    por_conta: { username: string; views: number; videos: number }[];
    calor: (number | null)[][]; // média por post; null = nenhum post ali
  };
}
export function getOverview(dias: number): Promise<Overview> {
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "America/Sao_Paulo";
  return apiGetAsync(`${PUB}/overview?${new URLSearchParams({ dias: String(dias), tz })}`);
}

export type PostGrupo = "fila" | "postados" | "falhas";
export type PostOrdem = "recentes" | "views";
export function listPosts(grupo: PostGrupo, limit = 60, ordem: PostOrdem = "recentes"): Promise<{ itens: CalendarItem[]; tem_mais: boolean }> {
  return apiGetAsync(`${PUB}/posts?grupo=${grupo}&limit=${limit}&ordem=${ordem}`);
}

// miniaturas/arquivos vão em <img>/<video>, que não mandam cabeçalho: o token vai na URL
const comToken = (path: string) => `${path}?token=${encodeURIComponent(getToken() ?? "")}`;
export const mediaThumbUrl = (id: number) => comToken(`${BASE}/${id}/thumb`);
export const videoThumbUrl = (id: number) => comToken(`/api/v1/videos/${id}/thumb`);
export const contentThumbUrl = (id: number) => comToken(`${PUB}/content/${id}/thumb`);
export const contentFileUrl = (id: number) => comToken(`${PUB}/content/${id}/file`);

export function getCalendar(start: string, end: string): Promise<CalendarItem[]> {
  const q = new URLSearchParams({ start, end });
  return apiGetAsync(`${PUB}/calendar?${q}`);
}
export function listPublications(params?: { account_id?: number; status?: PublicationStatus }): Promise<PubPublication[]> {
  const q = new URLSearchParams();
  if (params?.account_id != null) q.set("account_id", String(params.account_id));
  if (params?.status) q.set("status", params.status);
  const qs = q.toString();
  return apiGetAsync(`${PUB}/publications${qs ? `?${qs}` : ""}`);
}
export function reschedulePublication(id: number, scheduled_at: string): Promise<PubPublication> {
  return apiSend(`${PUB}/publications/${id}/reschedule`, "PATCH", { scheduled_at });
}

export function cancelPublications(ids: number[]): Promise<{ cancelados: number }> {
  return apiSend(`${PUB}/publications/cancel`, "POST", { ids });
}

export function postNowPublications(ids: number[]): Promise<{ adiantadas: number }> {
  return apiSend(`${PUB}/publications/post-now`, "POST", { ids });
}

export interface AccountErrorOut {
  account_id: number;
  username: string;
  erro: string;
  em: string | null;
}

export interface PubDashboard {
  aguardando_aprovacao: number;
  aprovados: number;
  agendados_hoje: number;
  publicados_hoje: number;
  falhas_hoje: number;
  contas_ativas: number;
  contas_total: number;
  proxies_ativos: number;
  proxies_inativos: number;
  proxies_total: number;
  stories_hoje: number;
  stories_configuradas: number;
  sessoes_validas: number;
  sessoes_expiradas: number;
  em_execucao: number;
  retries: number;
  ultimos_erros: AccountErrorOut[];
}
export function getPubDashboard(): Promise<PubDashboard> {
  return apiGetAsync(`${PUB}/dashboard`);
}

export interface TimelineItem {
  horario: string;
  account_username: string;
  status: PublicationStatus;
  kind: "reel" | "story";
}
export function getTimeline(limit = 30): Promise<TimelineItem[]> {
  return apiGetAsync(`${PUB}/timeline?limit=${limit}`);
}

export interface PubLog {
  id: number;
  account_id: number | null;
  publication_id: number | null;
  nivel: "info" | "aviso" | "erro";
  mensagem: string;
  criado_em: string;
}
export function getLogs(params?: { account_id?: number; publication_id?: number }): Promise<PubLog[]> {
  const q = new URLSearchParams();
  if (params?.account_id != null) q.set("account_id", String(params.account_id));
  if (params?.publication_id != null) q.set("publication_id", String(params.publication_id));
  const qs = q.toString();
  return apiGetAsync(`${PUB}/logs${qs ? `?${qs}` : ""}`);
}

// ---------- Notificações (push) ----------
export interface NotificationPrefs {
  reel_publicado: boolean;
  story_publicado: boolean;
  reel_falhou: boolean;
  story_falhou: boolean;
  perfil_desconectado: boolean;
}
const NOTIF = "/api/v1/notifications";
export function getNotifications(): Promise<{ chave_publica: string; prefs: NotificationPrefs }> {
  return apiGetAsync(NOTIF);
}
export function saveNotificationPrefs(prefs: NotificationPrefs): Promise<NotificationPrefs> {
  return apiSend(`${NOTIF}/prefs`, "PUT", prefs);
}
export function subscribePush(s: { endpoint: string; p256dh: string; auth: string }): Promise<null> {
  return apiSend(`${NOTIF}/subscribe`, "POST", s);
}
export function unsubscribePush(endpoint: string): Promise<null> {
  return apiSend(`${NOTIF}/unsubscribe`, "POST", { endpoint });
}
export function testPush(endpoint: string): Promise<null> {
  return apiSend(`${NOTIF}/test`, "POST", { endpoint });
}
