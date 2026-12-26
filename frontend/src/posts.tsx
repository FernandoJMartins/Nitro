/** Peças visuais de um post, iguais no Início, na Fila e no Calendário:
 * miniatura com horário, e a folha que abre ao tocar (vídeo + ações). */
import { useEffect, useState, type DragEvent, type ReactNode } from "react";
import { AlertTriangle, Check, CirclePause, Clock, Eye, Film, Heart, Image as ImageIcon, Loader, Send, Trash2, X } from "lucide-react";
import { ErrorBanner, Modal, confirmar } from "./Dialog";
import { KIND_LABEL, pubStatus } from "./labels";
import { irPara } from "./nav";
import {
  cancelPublications,
  contentFileUrl,
  contentThumbUrl,
  postNowPublications,
  reschedulePublication,
  type CalendarItem,
  type PublicationStatus,
} from "./api";

export type Situacao = "ok" | "falha" | "parado" | "enviando" | "fila" | "cancelado";

export function situacao(p: { status: PublicationStatus; parado?: boolean }): Situacao {
  if (p.status === "PUBLISHED") return "ok";
  if (p.status === "FAILED") return "falha";
  if (p.status === "CANCELLED") return "cancelado";
  if (p.status === "UPLOADING" || p.status === "PROCESSING") return "enviando";
  return p.parado ? "parado" : "fila";
}

const ICONE = { ok: Check, falha: X, parado: CirclePause, enviando: Loader, fila: Clock, cancelado: X };

export const hora = (iso: string) => new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });

export function chaveDia(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function nomeDia(d: Date): string {
  const dif = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000);
  if (dif === 0) return "Hoje";
  if (dif === 1) return "Amanhã";
  if (dif === -1) return "Ontem";
  const t = d.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
  return t[0].toUpperCase() + t.slice(1);
}

const compacto = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });
/** 1234 -> "1,2 mil" */
export const curto = (n: number) => compacto.format(n);
/** sem casa decimal a partir de 10 mil: cabe nos quadros do calendário */
const curtinho = (n: number) => curto(n >= 10000 ? Math.round(n / 1000) * 1000 : n);
export const nViews = (n: number) => `${curto(n)} ${n === 1 ? "view" : "views"}`;

export const editavel = (s: PublicationStatus) => s === "PENDING" || s === "RETRYING" || s === "FAILED";
export const movivel = (s: PublicationStatus) => s === "PENDING" || s === "RETRYING";

/** Total de views de um grupo de posts; nada quando nenhum foi consultado ainda. */
export function TotalViews({ posts, className = "total-views" }: { posts: CalendarItem[]; className?: string }) {
  const lidos = posts.filter((p) => p.views !== null);
  if (!lidos.length) return null;
  const total = lidos.reduce((s, p) => s + (p.views ?? 0), 0);
  return (
    <span className={className} title={`${total.toLocaleString("pt-BR")} views`}>
      <Eye size={15} aria-hidden="true" /> {className === "total-views" ? curto(total) : curtinho(total)}
    </span>
  );
}

/** "hoje, 09:12" */
export const quandoFoi = (iso: string) => `${nomeDia(new Date(iso)).toLowerCase()}, ${hora(iso)}`;

/** Imagem que nunca fica quebrada: sem miniatura, mostra um ícone neutro. */
export function Thumb({ src, icon, className = "" }: { src: string | null; icon?: ReactNode; className?: string }) {
  const [falhou, setFalhou] = useState(false);
  useEffect(() => setFalhou(false), [src]);
  return (
    <span className={`th ${className}`}>
      {src && !falhou ? (
        <img src={src} alt="" loading="lazy" decoding="async" draggable={false} onError={() => setFalhou(true)} />
      ) : (
        icon ?? <Film size={22} strokeWidth={1.5} aria-hidden="true" />
      )}
    </span>
  );
}

export function PostTile({
  item,
  onOpen,
  selecionado,
  comData,
  draggable,
  onDragStart,
}: {
  item: CalendarItem;
  onOpen: () => void;
  /** undefined = fora do modo de seleção */
  selecionado?: boolean;
  /** mostra o dia no lugar da hora (listas que não são por dia) */
  comData?: boolean;
  draggable?: boolean;
  onDragStart?: (e: DragEvent) => void;
}) {
  const sit = situacao(item);
  const Icone = ICONE[sit];
  return (
    <button
      type="button"
      className={`post${selecionado ? " sel" : ""}`}
      onClick={onOpen}
      draggable={draggable}
      onDragStart={onDragStart}
      aria-pressed={selecionado}
      aria-label={`${KIND_LABEL[item.kind]} de @${item.account_username}, ${hora(item.quando)}, ${sit === "parado" ? "parado" : pubStatus(item.status)}${item.views !== null ? `, ${nViews(item.views)}` : ""}`}
    >
      <Thumb
        src={contentThumbUrl(item.content_id)}
        icon={item.kind === "story" ? <ImageIcon size={22} strokeWidth={1.5} /> : undefined}
      />
      <span className={`post-sit s-${sit}`}>
        <Icone size={12} strokeWidth={3} aria-hidden="true" />
      </span>
      {item.kind === "story" && <span className="post-kind">Story</span>}
      {item.views !== null && (
        <span className="post-kind post-views">
          <Eye size={13} strokeWidth={2.25} aria-hidden="true" /> {curto(item.views)}
        </span>
      )}
      <span className="post-info">
        <strong>{comData ? new Date(item.quando).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" }) : hora(item.quando)}</strong>
        <span>@{item.account_username}</span>
      </span>
      {selecionado !== undefined && <span className="post-check">{selecionado && <Check size={14} strokeWidth={3} />}</span>}
    </button>
  );
}

const TEXTO: Record<Situacao, string> = {
  ok: "Postado",
  falha: "Não foi postado",
  parado: "Parado",
  enviando: "Enviando agora",
  fila: "Na fila",
  cancelado: "Cancelado",
};

function paraInput(iso: string): string {
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

/** Folha do post: vídeo grande e o que dá para fazer com ele. */
export function PostSheet({ item, onClose, onChange }: { item: CalendarItem; onClose: () => void; onChange: () => void }) {
  const [quando, setQuando] = useState(paraInput(item.scheduled_at));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const sit = situacao(item);
  const Icone = ICONE[sit];
  const mudou = quando !== paraInput(item.scheduled_at);
  const imagem = /\.(jpe?g|png|webp)$/i.test(item.caminho);

  async function executar(acao: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await acao();
      onChange();
      onClose();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }

  async function postar() {
    if (
      await confirmar({
        title: "Postar agora?",
        message: `Vai para @${item.account_username} em alguns segundos.`,
        confirmLabel: "Postar agora",
        tone: "primary",
      })
    )
      executar(() => postNowPublications([item.publication_id]));
  }

  async function tirar() {
    if (
      await confirmar({
        title: "Tirar da fila?",
        message: item.kind === "story" ? "Este story não será postado." : "O vídeo volta para Aprovar. Nada é apagado.",
        confirmLabel: "Tirar da fila",
      })
    )
      executar(() => cancelPublications([item.publication_id]));
  }

  return (
    <Modal title={`@${item.account_username}`} onClose={onClose} scroll>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <div className="sheet-media">
        {item.tem_arquivo && !imagem ? (
          <video src={contentFileUrl(item.content_id)} poster={contentThumbUrl(item.content_id)} controls playsInline preload="none" />
        ) : (
          <Thumb src={item.tem_arquivo ? contentFileUrl(item.content_id) : contentThumbUrl(item.content_id)} />
        )}
      </div>
      <div className="sheet-status">
        <span className={`dot s-${sit}`}>
          <Icone size={12} strokeWidth={3} aria-hidden="true" />
        </span>
        <div>
          <strong>{TEXTO[sit]}</strong>
          <span>
            {KIND_LABEL[item.kind]} · {nomeDia(new Date(item.quando))}, {hora(item.quando)}
          </span>
        </div>
      </div>
      {item.views !== null && (
        <dl className="sheet-nums">
          <div>
            <dt>
              <Eye size={16} aria-hidden="true" /> Views
            </dt>
            <dd>{item.views.toLocaleString("pt-BR")}</dd>
          </div>
          <div>
            <dt>
              <Heart size={16} aria-hidden="true" /> Curtidas
            </dt>
            <dd>{(item.curtidas ?? 0).toLocaleString("pt-BR")}</dd>
          </div>
          {item.views_em && <small>Atualizado {quandoFoi(item.views_em)}</small>}
        </dl>
      )}
      {sit === "falha" && item.erro && <p className="sheet-erro">{item.erro}</p>}
      {sit === "parado" && (
        <button type="button" className="aviso" onClick={() => irPara("/contas")}>
          <AlertTriangle size={18} aria-hidden="true" />
          <span>O perfil está pausado ou desconectado. Este post só sai depois que ele voltar.</span>
          <b>Ver perfil</b>
        </button>
      )}
      {item.legenda && <p className="sheet-legenda">{item.legenda}</p>}

      {movivel(item.status) && (
        <label className="field">
          Horário
          <span className="sheet-hora">
            <input type="datetime-local" value={quando} onChange={(e) => setQuando(e.target.value)} />
            {mudou && (
              <button
                type="button"
                className="btn primary"
                disabled={!quando || busy}
                onClick={() => executar(() => reschedulePublication(item.publication_id, new Date(quando).toISOString()))}
              >
                Salvar
              </button>
            )}
          </span>
        </label>
      )}
      {editavel(item.status) && (
        <div className="sheet-acoes">
          <button type="button" className="btn primary" disabled={busy || sit === "parado"} onClick={postar}>
            <Send size={16} aria-hidden="true" /> {sit === "falha" ? "Tentar de novo" : "Postar agora"}
          </button>
          <button type="button" className="btn danger" disabled={busy} onClick={tirar}>
            <Trash2 size={16} aria-hidden="true" /> Tirar da fila
          </button>
        </div>
      )}
    </Modal>
  );
}
