import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, Download, Ellipsis, Folder as FolderIcon, FolderPlus, Link2, Music, Pencil, Play, Plus, Search, Trash2, Upload } from "lucide-react";
import { ConfirmDialog, DropdownMenu, ErrorBanner, MenuItem, Modal, NameDialog, confirmar } from "./Dialog";
import { Thumb } from "./posts";
import {
  createFolder,
  deleteFolder,
  deleteMedia,
  downloadUrl,
  importMusicLink,
  listFolders,
  listMedia,
  mediaThumbUrl,
  renameFolder,
  uploadMedia,
  type Folder,
  type Media,
  type MediaType,
} from "./api";

// o que vive DENTRO de uma pasta, e para que serve
const TIPOS: { tipo: MediaType; label: string; accept: string; uso: string }[] = [
  { tipo: "video", label: "Vídeos", accept: "video/*", uso: "Fundo dos vídeos gerados." },
  { tipo: "photo", label: "Fotos", accept: "image/*", uso: "Fundo dos vídeos gerados e stories." },
  { tipo: "photo_hot", label: "Fotos hot", accept: "image/*", uso: "Aparecem no flash do desafio do pause." },
  { tipo: "overlay", label: "Sobreposição", accept: "image/*", uso: "Imagem fixa por cima do vídeo." },
  { tipo: "final_clip", label: "Final", accept: "image/*,video/*", uso: "Foto ou vídeo que fecha o vídeo gerado." },
];

const VIDEO_RE = /\.(mp4|mov|mkv|webm|avi)$/i;
const ehVideo = (m: Media) => m.tipo === "video" || VIDEO_RE.test(m.caminho);

function tamanho(bytes: number): string {
  const mb = bytes / 1024 / 1024;
  return mb < 1 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${mb.toFixed(1).replace(".", ",")} MB`;
}
const tempo = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;

type Dialogo = { kind: "criar" } | { kind: "renomear" | "apagar"; folder: Folder } | { kind: "link" } | null;

export default function MediaLibrary() {
  const [view, setView] = useState<"pastas" | "musicas">("pastas");
  const [folders, setFolders] = useState<Folder[] | null>(null);
  const [pasta, setPasta] = useState<Folder | null>(null);
  const [tipo, setTipo] = useState<MediaType>("video");
  const [items, setItems] = useState<Media[] | null>(null);
  const [counts, setCounts] = useState<Partial<Record<MediaType, number>>>({});
  const [envio, setEnvio] = useState<{ feito: number; total: number } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busca, setBusca] = useState("");
  const [dialogo, setDialogo] = useState<Dialogo>(null);
  const [aberta, setAberta] = useState<Media | null>(null);
  const [over, setOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  // importação de áudio por link do Instagram
  const [link, setLink] = useState("");
  const [linkBusy, setLinkBusy] = useState(false);
  const [linkErro, setLinkErro] = useState<unknown>(null);

  const loadFolders = () => listFolders().then(setFolders).catch(setError);
  const loadCounts = (f: Folder) =>
    Promise.all(TIPOS.map((t) => listMedia(t.tipo, f.id)))
      .then((r) => setCounts(Object.fromEntries(TIPOS.map((t, i) => [t.tipo, r[i].length]))))
      .catch(() => {});
  async function loadItems() {
    try {
      setItems(view === "musicas" ? await listMedia("music") : pasta ? await listMedia(tipo, pasta.id) : []);
    } catch (e) {
      setError(e);
    }
  }

  useEffect(() => {
    if (view === "pastas" && !pasta) loadFolders();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, pasta]);
  useEffect(() => {
    let vivo = true;
    setItems(null);
    const p = view === "musicas" ? listMedia("music") : pasta ? listMedia(tipo, pasta.id) : Promise.resolve([]);
    p.then((x) => vivo && setItems(x)).catch((e) => vivo && setError(e));
    return () => {
      vivo = false;
    };
  }, [view, pasta?.id, tipo]);
  useEffect(() => {
    setCounts({});
    if (pasta) loadCounts(pasta);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pasta?.id]);

  async function enviar(files: FileList | null) {
    if (!files?.length || envio) return;
    const lista = Array.from(files);
    setError(null);
    try {
      for (let i = 0; i < lista.length; i++) {
        setEnvio({ feito: i, total: lista.length });
        await uploadMedia(view === "musicas" ? "music" : tipo, lista[i], view === "musicas" ? null : pasta?.id);
      }
    } catch (e) {
      setError(e);
    } finally {
      setEnvio(null);
      if (inputRef.current) inputRef.current.value = "";
      await loadItems();
      if (pasta) loadCounts(pasta);
    }
  }

  async function excluir(m: Media) {
    const ok = await confirmar({
      title: m.tipo === "music" ? "Excluir esta música?" : "Excluir esta mídia?",
      message: "Isso não pode ser desfeito.",
      confirmLabel: "Excluir",
    });
    if (!ok) return;
    try {
      await deleteMedia(m.id);
      setAberta(null);
      await loadItems();
      if (pasta) loadCounts(pasta);
    } catch (e) {
      setError(e);
    }
  }

  async function importarLink() {
    if (!link.trim()) return;
    setLinkBusy(true);
    setLinkErro(null);
    try {
      await importMusicLink(link.trim());
      setLink("");
      setDialogo(null);
      await loadItems();
    } catch (e) {
      setLinkErro(e);
    } finally {
      setLinkBusy(false);
    }
  }

  async function acaoPasta(acao: () => Promise<void>) {
    try {
      await acao();
      setDialogo(null);
      await loadFolders();
    } catch (e) {
      setError(e);
      setDialogo(null);
    }
  }

  const nomes = useMemo(() => (folders ?? []).map((f) => f.nome), [folders]);
  const filtradas = (folders ?? []).filter((f) => f.nome.toLowerCase().includes(busca.trim().toLowerCase()));
  const atual = TIPOS.find((t) => t.tipo === tipo)!;

  const botaoEnviar = (
    <>
      <button type="button" className="btn primary" disabled={!!envio} onClick={() => inputRef.current?.click()}>
        <Upload size={16} aria-hidden="true" /> {envio ? `Enviando ${envio.feito + 1} de ${envio.total}…` : "Enviar"}
      </button>
      <input ref={inputRef} type="file" accept={view === "musicas" ? "audio/*" : atual.accept} multiple hidden onChange={(e) => enviar(e.target.files)} />
    </>
  );
  // no computador dá para soltar arquivos em qualquer lugar da lista
  const soltar = {
    onDragOver: (e: React.DragEvent) => {
      e.preventDefault();
      setOver(true);
    },
    onDragLeave: (e: React.DragEvent) => {
      if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false);
    },
    onDrop: (e: React.DragEvent) => {
      e.preventDefault();
      setOver(false);
      enviar(e.dataTransfer.files);
    },
  };

  return (
    <>
      <ErrorBanner error={error} onClose={() => setError(null)} />

      {!pasta && (
        <div className="barra">
          <div className="seg" role="group" aria-label="Mostrar">
            {(["pastas", "musicas"] as const).map((v) => (
              <button key={v} type="button" className={`seg-btn${v === view ? " active" : ""}`} aria-pressed={v === view} onClick={() => setView(v)}>
                {v === "pastas" ? "Pastas" : "Músicas"}
              </button>
            ))}
          </div>
          {view === "pastas" ? (
            <button type="button" className="btn primary" onClick={() => setDialogo({ kind: "criar" })}>
              <Plus size={16} aria-hidden="true" /> Pasta
            </button>
          ) : (
            <span className="barra-acoes">
              <button type="button" className="btn" onClick={() => setDialogo({ kind: "link" })}>
                <Link2 size={16} aria-hidden="true" /> Link
              </button>
              {botaoEnviar}
            </span>
          )}
        </div>
      )}

      {/* ---------- pastas ---------- */}
      {view === "pastas" && !pasta && (
        <>
          {(folders?.length ?? 0) > 8 && (
            <label className="busca">
              <Search size={18} aria-hidden="true" />
              <input type="search" placeholder="Buscar pasta" value={busca} onChange={(e) => setBusca(e.target.value)} />
            </label>
          )}
          {folders === null && !error && <div className="loading">Carregando…</div>}
          {folders?.length === 0 && (
            <div className="vazio">
              <FolderPlus size={36} strokeWidth={1.25} aria-hidden="true" />
              <p>Crie uma pasta para guardar os vídeos e fotos de um tema.</p>
            </div>
          )}
          {!!folders?.length && filtradas.length === 0 && <div className="vazio">Nenhuma pasta com esse nome.</div>}
          <div className="pastas">
            {filtradas.map((f) => (
              <button
                key={f.id}
                type="button"
                className="pasta"
                onClick={() => {
                  setPasta(f);
                  setTipo("video");
                }}
              >
                <Thumb src={f.capa_id ? mediaThumbUrl(f.capa_id) : null} icon={<FolderIcon size={32} strokeWidth={1.25} aria-hidden="true" />} />
                <strong>{f.nome}</strong>
                <small>{f.total === 0 ? "Vazia" : f.total === 1 ? "1 item" : `${f.total} itens`}</small>
              </button>
            ))}
          </div>
        </>
      )}

      {/* ---------- dentro de uma pasta ---------- */}
      {pasta && (
        <div className={over ? "soltar over" : "soltar"} {...soltar}>
          <div className="topo">
            <button type="button" className="iconbtn" aria-label="Voltar para as pastas" onClick={() => setPasta(null)}>
              <ArrowLeft size={22} />
            </button>
            <h2>{pasta.nome}</h2>
            <DropdownMenu
              trigger={({ toggle }) => (
                <button type="button" className="iconbtn" aria-label="Opções da pasta" onClick={toggle}>
                  <Ellipsis size={22} />
                </button>
              )}
            >
              {(close) => (
                <>
                  <MenuItem
                    onClick={() => {
                      close();
                      setDialogo({ kind: "renomear", folder: pasta });
                    }}
                  >
                    <Pencil size={16} /> Renomear
                  </MenuItem>
                  <MenuItem
                    danger
                    onClick={() => {
                      close();
                      setDialogo({ kind: "apagar", folder: pasta });
                    }}
                  >
                    <Trash2 size={16} /> Apagar pasta
                  </MenuItem>
                </>
              )}
            </DropdownMenu>
          </div>
          <div className="chips" role="group" aria-label="Tipo de mídia">
            {TIPOS.map((t) => (
              <button key={t.tipo} type="button" className={`chip${t.tipo === tipo ? " active" : ""}`} aria-pressed={t.tipo === tipo} onClick={() => setTipo(t.tipo)}>
                {t.label} {!!counts[t.tipo] && <small>{counts[t.tipo]}</small>}
              </button>
            ))}
          </div>
          <div className="barra">
            <span className="uso">{atual.uso}</span>
            {botaoEnviar}
          </div>
          {items === null && !error && <div className="loading">Carregando…</div>}
          {items?.length === 0 && <div className="vazio">Nada aqui ainda.</div>}
          <div className="fotos">
            {items?.map((m) => (
              <button key={m.id} type="button" className="foto" onClick={() => setAberta(m)} aria-label={m.nome_original}>
                <Thumb src={mediaThumbUrl(m.id)} />
                {ehVideo(m) && (
                  <span className="foto-tempo">
                    <Play size={10} fill="currentColor" aria-hidden="true" /> {m.duracao != null && tempo(m.duracao)}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* ---------- músicas ---------- */}
      {view === "musicas" && (
        <div className={over ? "soltar over" : "soltar"} {...soltar}>
          {items === null && !error && <div className="loading">Carregando…</div>}
          {items?.length === 0 && (
            <div className="vazio">
              <Music size={36} strokeWidth={1.25} aria-hidden="true" />
              <p>As músicas daqui podem ser usadas em qualquer vídeo.</p>
            </div>
          )}
          <ul className="linhas musicas">
            {items?.map((m) => (
              <li key={m.id}>
                <div>
                  <span className="corta">{m.nome_original}</span>
                  <audio controls preload="none" src={downloadUrl(m.id)} />
                </div>
                <a href={downloadUrl(m.id)} download className="iconbtn" aria-label={`Baixar ${m.nome_original}`}>
                  <Download size={18} />
                </a>
                <button type="button" className="iconbtn perigo" aria-label={`Excluir ${m.nome_original}`} onClick={() => excluir(m)}>
                  <Trash2 size={18} />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* ---------- folhas ---------- */}
      {aberta && (
        <Modal title={atual.label} onClose={() => setAberta(null)} scroll>
          <div className="sheet-media">
            {ehVideo(aberta) ? (
              <video src={downloadUrl(aberta.id)} poster={mediaThumbUrl(aberta.id)} controls playsInline preload="none" />
            ) : (
              <Thumb src={downloadUrl(aberta.id)} />
            )}
          </div>
          <p className="sheet-legenda corta">{aberta.nome_original}</p>
          <small className="uso">{tamanho(aberta.tamanho_bytes)}</small>
          <div className="sheet-acoes">
            <a href={downloadUrl(aberta.id)} className="btn" download>
              <Download size={16} aria-hidden="true" /> Baixar
            </a>
            <button type="button" className="btn danger" onClick={() => excluir(aberta)}>
              <Trash2 size={16} aria-hidden="true" /> Excluir
            </button>
          </div>
        </Modal>
      )}
      {dialogo?.kind === "link" && (
        <Modal title="Importar áudio do Instagram" onClose={() => setDialogo(null)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              importarLink();
            }}
          >
            <ErrorBanner error={linkErro} onClose={() => setLinkErro(null)} />
            <label className="field">
              Link do áudio
              <input className="modal-input" type="url" autoFocus placeholder="instagram.com/reels/audio/…" value={link} onChange={(e) => setLink(e.target.value)} />
              <span className="field-help">Funciona com sons originais. Músicas de gravadora não podem ser baixadas.</span>
            </label>
            <div className="modal-actions">
              <button type="submit" className="btn primary" disabled={linkBusy || !link.trim()}>
                {linkBusy ? "Importando…" : "Importar"}
              </button>
            </div>
          </form>
        </Modal>
      )}
      {dialogo?.kind === "criar" && (
        <NameDialog
          title="Nova pasta"
          initial=""
          confirmLabel="Criar"
          placeholder="Ex.: Campanha de verão"
          taken={nomes}
          onConfirm={(nome) =>
            acaoPasta(async () => {
              setPasta(await createFolder(nome));
              setTipo("video");
            })
          }
          onClose={() => setDialogo(null)}
        />
      )}
      {dialogo?.kind === "renomear" && (
        <NameDialog
          title="Renomear pasta"
          initial={dialogo.folder.nome}
          confirmLabel="Salvar"
          placeholder="Nome da pasta"
          taken={nomes}
          onConfirm={(nome) => acaoPasta(async () => setPasta(await renameFolder(dialogo.folder.id, nome)))}
          onClose={() => setDialogo(null)}
        />
      )}
      {dialogo?.kind === "apagar" && (
        <ConfirmDialog
          title={`Apagar "${dialogo.folder.nome}"?`}
          confirmLabel="Apagar pasta"
          message="As mídias não são apagadas, só saem da pasta."
          onConfirm={() =>
            acaoPasta(async () => {
              await deleteFolder(dialogo.folder.id);
              setPasta(null);
            })
          }
          onClose={() => setDialogo(null)}
        />
      )}
    </>
  );
}
