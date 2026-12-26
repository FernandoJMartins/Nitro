import { useEffect, useMemo, useState } from "react";
import { Check, Download, Ellipsis, FileArchive, Play, Trash2 } from "lucide-react";
import { DropdownMenu, ErrorBanner, MenuItem, Modal, confirmar } from "./Dialog";
import { irPara } from "./nav";
import { Thumb, chaveDia, nomeDia } from "./posts";
import { deleteVideos, downloadVideoZip, getHistory, videoDownloadUrl, videoThumbUrl, type GeneratedVideo } from "./api";

const TIPO: Record<string, string> = { pause: "Pause", imagem: "Imagem", final: "Final", texto: "Texto", persiana: "Persiana" };
const nVideos = (n: number) => (n === 1 ? "1 vídeo" : `${n} vídeos`);
type Grupo = { chave: string; titulo: string; lote: number | null; videos: GeneratedVideo[] };

async function baixar(videos: GeneratedVideo[]) {
  for (const v of videos) {
    const a = document.createElement("a");
    a.href = videoDownloadUrl(v.id);
    a.download = `video_${v.id}.mp4`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    await new Promise((r) => setTimeout(r, 500));
  }
}

export default function History() {
  const [items, setItems] = useState<GeneratedVideo[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [sel, setSel] = useState<Set<number> | null>(null); // null = fora do modo de seleção
  const [filtro, setFiltro] = useState("");
  const [aberto, setAberto] = useState<GeneratedVideo | null>(null);

  const refresh = () => getHistory().then(setItems).catch(setError);
  useEffect(() => {
    refresh();
  }, []);

  // um grupo por lote de cada dia, do mais novo para o mais antigo
  const grupos = useMemo(() => {
    const m = new Map<string, Grupo>();
    for (const v of items ?? []) {
      const d = new Date(v.criado_em);
      const chave = `${chaveDia(d)}|${v.job_id ?? ""}`;
      const g = m.get(chave) ?? { chave, titulo: nomeDia(d), lote: v.job_id, videos: [] };
      g.videos.push(v);
      m.set(chave, g);
    }
    return [...m.values()];
  }, [items]);
  const dias = [...new Map(grupos.map((g) => [g.chave.split("|")[0], g.titulo]))];
  const visiveis = grupos.filter((g) => !filtro || g.chave === filtro || g.chave.split("|")[0] === filtro);

  function alternar(id: number) {
    setSel((s) => {
      const n = new Set(s);
      n.has(id) ? n.delete(id) : n.add(id);
      return n;
    });
  }

  async function apagar(videos: GeneratedVideo[]) {
    const ok = await confirmar({
      title: `Apagar ${nVideos(videos.length)}?`,
      message: "Isso não pode ser desfeito.",
      confirmLabel: "Apagar",
    });
    if (!ok) return;
    try {
      await deleteVideos(videos.map((v) => v.id));
      setAberto(null);
      setSel(null);
      refresh();
    } catch (e) {
      setError(e);
    }
  }

  const escolhidos = (items ?? []).filter((v) => sel?.has(v.id));
  return (
    <>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {items === null && !error && <div className="loading">Carregando…</div>}
      {items?.length === 0 && (
        <div className="vazio">
          <p>Os vídeos que você gerar aparecem aqui.</p>
          <button type="button" className="btn primary" onClick={() => irPara("/criar")}>
            Criar vídeos
          </button>
        </div>
      )}
      {!!items?.length && (
        <div className="barra">
          <select aria-label="Filtrar vídeos" value={filtro} onChange={(e) => setFiltro(e.target.value)}>
            <option value="">Todos os vídeos</option>
            <optgroup label="Dia">
              {dias.map(([k, t]) => (
                <option key={k} value={k}>
                  {t}
                </option>
              ))}
            </optgroup>
            <optgroup label="Lote">
              {grupos
                .filter((g) => g.lote !== null)
                .map((g) => (
                  <option key={g.chave} value={g.chave}>
                    Lote {g.lote}
                  </option>
                ))}
            </optgroup>
          </select>
          <button type="button" className="linkbtn" onClick={() => setSel(sel ? null : new Set())}>
            {sel ? "Cancelar" : "Selecionar"}
          </button>
        </div>
      )}

      {visiveis.map((g) => (
        <section key={g.chave} className="dia">
          <h2>
            {g.titulo} <span>{g.lote !== null ? `lote ${g.lote} · ${g.videos.length}` : g.videos.length}</span>
            <DropdownMenu
              trigger={({ toggle }) => (
                <button type="button" className="iconbtn" aria-label={`Opções de ${g.titulo}`} onClick={toggle}>
                  <Ellipsis size={20} />
                </button>
              )}
            >
              {(close) => (
                <>
                  <MenuItem
                    onClick={() => {
                      close();
                      downloadVideoZip(g.videos.map((v) => v.id), g.lote !== null ? `videos_lote_${g.lote}.zip` : "videos.zip");
                    }}
                  >
                    <FileArchive size={16} /> Baixar em ZIP
                  </MenuItem>
                  <MenuItem
                    onClick={() => {
                      close();
                      baixar(g.videos);
                    }}
                  >
                    <Download size={16} /> Baixar um a um
                  </MenuItem>
                  <MenuItem
                    danger
                    onClick={() => {
                      close();
                      apagar(g.videos);
                    }}
                  >
                    <Trash2 size={16} /> Apagar {nVideos(g.videos.length)}
                  </MenuItem>
                </>
              )}
            </DropdownMenu>
          </h2>
          <div className="posts">
            {g.videos.map((v) => (
              <button
                key={v.id}
                type="button"
                className={`post${sel?.has(v.id) ? " sel" : ""}`}
                aria-pressed={sel ? sel.has(v.id) : undefined}
                aria-label={v.texto || `Vídeo ${v.id}`}
                onClick={() => (sel ? alternar(v.id) : setAberto(v))}
              >
                <Thumb src={videoThumbUrl(v.id)} />
                <span className="foto-tempo">
                  <Play size={10} fill="currentColor" aria-hidden="true" /> {v.duracao != null && `${Math.round(v.duracao)}s`}
                </span>
                {sel && <span className="post-check">{sel.has(v.id) && <Check size={14} strokeWidth={3} />}</span>}
              </button>
            ))}
          </div>
        </section>
      ))}

      {escolhidos.length > 0 && (
        <div className="lote">
          <span>{escolhidos.length}</span>
          <button type="button" className="btn primary" onClick={() => downloadVideoZip(escolhidos.map((v) => v.id))}>
            <FileArchive size={16} aria-hidden="true" /> ZIP
          </button>
          <button type="button" className="btn" onClick={() => baixar(escolhidos)}>
            <Download size={16} aria-hidden="true" /> Baixar
          </button>
          <button type="button" className="btn danger" onClick={() => apagar(escolhidos)}>
            <Trash2 size={16} aria-hidden="true" /> Apagar
          </button>
        </div>
      )}

      {aberto && (
        <Modal title={aberto.tipo_video ? (TIPO[aberto.tipo_video] ?? "Vídeo") : "Vídeo"} onClose={() => setAberto(null)} scroll>
          <div className="sheet-media">
            <video src={videoDownloadUrl(aberto.id)} poster={videoThumbUrl(aberto.id)} controls playsInline preload="none" />
          </div>
          {aberto.texto && <p className="sheet-legenda forte">{aberto.texto}</p>}
          {aberto.legenda && <p className="sheet-legenda">{aberto.legenda}</p>}
          <div className="sheet-acoes">
            <a href={videoDownloadUrl(aberto.id)} download className="btn primary">
              <Download size={16} aria-hidden="true" /> Baixar
            </a>
            <button type="button" className="btn danger" onClick={() => apagar([aberto])}>
              <Trash2 size={16} aria-hidden="true" /> Apagar
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
