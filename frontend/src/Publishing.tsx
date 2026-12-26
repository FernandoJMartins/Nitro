import { useEffect, useMemo, useState } from "react";
import { ArrowDownWideNarrow, Send, Trash2 } from "lucide-react";
import { ErrorBanner, Modal, confirmar } from "./Dialog";
import { irPara } from "./nav";
import { PostSheet, PostTile, TotalViews, chaveDia, editavel, nomeDia } from "./posts";
import {
  cancelPublications,
  getLogs,
  listPosts,
  postNowPublications,
  type CalendarItem,
  type PostGrupo,
  type PostOrdem,
  type PubLog,
} from "./api";

const GRUPOS: { id: PostGrupo; label: string; vazio: string }[] = [
  { id: "fila", label: "Na fila", vazio: "Nada na fila." },
  { id: "postados", label: "Postados", vazio: "Nenhum post ainda." },
  { id: "falhas", label: "Falharam", vazio: "Nenhuma falha. Tudo certo por aqui." },
];

function Registro({ onClose }: { onClose: () => void }) {
  const [logs, setLogs] = useState<PubLog[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    getLogs().then(setLogs).catch(setError);
  }, []);
  return (
    <Modal title="Registro técnico" onClose={onClose} scroll>
      <ErrorBanner error={error} />
      <ul className="linhas">
        {logs?.map((l) => (
          <li key={l.id}>
            <div>
              <span className={l.nivel === "erro" ? "st-danger" : ""}>{l.mensagem}</span>
              <small>{new Date(l.criado_em).toLocaleString("pt-BR")}</small>
            </div>
          </li>
        ))}
      </ul>
      {logs?.length === 0 && <div className="vazio">Nada registrado.</div>}
    </Modal>
  );
}

export default function Publishing() {
  // "Ver ranking" no Início abre direto nos mais vistos
  const [ranking] = useState(() => new URLSearchParams(window.location.search).get("ver") === "views");
  const [grupo, setGrupo] = useState<PostGrupo>(ranking ? "postados" : "fila");
  const [ordem, setOrdem] = useState<PostOrdem>(ranking ? "views" : "recentes");
  const [limite, setLimite] = useState(60);
  const [itens, setItens] = useState<CalendarItem[] | null>(null);
  const [temMais, setTemMais] = useState(false);
  const [aberto, setAberto] = useState<CalendarItem | null>(null);
  const [sel, setSel] = useState<Set<number> | null>(null); // null = fora do modo de seleção
  const [busy, setBusy] = useState(false);
  const [registro, setRegistro] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [versao, setVersao] = useState(0);
  const recarregar = () => setVersao((v) => v + 1);

  useEffect(() => {
    let vivo = true;
    const load = () =>
      listPosts(grupo, limite, ordem)
        .then((r) => {
          if (!vivo) return;
          setItens(r.itens);
          setTemMais(r.tem_mais);
        })
        .catch((e) => vivo && setError(e));
    load();
    const id = setInterval(load, 20000);
    return () => {
      vivo = false;
      clearInterval(id);
    };
  }, [grupo, limite, ordem, versao]);

  const porViews = grupo === "postados" && ordem === "views";
  const dias = useMemo(() => {
    if (porViews) return itens?.length ? [itens] : []; // ranking: uma lista só
    const m = new Map<string, CalendarItem[]>();
    for (const i of itens ?? []) {
      const k = chaveDia(new Date(i.quando));
      m.set(k, [...(m.get(k) ?? []), i]);
    }
    return [...m.values()];
  }, [itens, porViews]);

  function trocar(g: PostGrupo) {
    if (g === grupo) return;
    setGrupo(g);
    setItens(null);
    setLimite(60);
    setSel(null);
    setOrdem("recentes");
  }

  function alternar(id: number) {
    setSel((s) => {
      const n = new Set(s);
      n.has(id) ? n.delete(id) : n.add(id);
      return n;
    });
  }

  async function emLote(postar: boolean) {
    if (!sel?.size) return;
    const n = sel.size === 1 ? "1 post" : `${sel.size} posts`;
    const ok = await confirmar(
      postar
        ? { title: `Postar ${n} agora?`, message: "Eles saem em seguida, sem esperar o horário.", confirmLabel: "Postar agora", tone: "primary" }
        : { title: `Tirar ${n} da fila?`, message: "Os vídeos voltam para Aprovar. Stories tirados da fila não são postados.", confirmLabel: "Tirar da fila" }
    );
    if (!ok) return;
    setBusy(true);
    try {
      await (postar ? postNowPublications : cancelPublications)([...sel]);
      setSel(null);
      recarregar();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const atual = GRUPOS.find((g) => g.id === grupo)!;
  return (
    <>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <div className="barra">
        <div className="seg" role="group" aria-label="Mostrar">
          {GRUPOS.map((g) => (
            <button key={g.id} type="button" className={`seg-btn${g.id === grupo ? " active" : ""}`} aria-pressed={g.id === grupo} onClick={() => trocar(g.id)}>
              {g.label}
            </button>
          ))}
        </div>
        {grupo === "postados" && (
          <button
            type="button"
            className="linkbtn"
            aria-pressed={porViews}
            onClick={() => {
              setItens(null);
              setLimite(60);
              setOrdem(porViews ? "recentes" : "views");
            }}
          >
            <ArrowDownWideNarrow size={18} aria-hidden="true" /> {porViews ? "Mais vistos" : "Recentes"}
          </button>
        )}
        {grupo !== "postados" && !!itens?.length && (
          <button type="button" className="linkbtn" onClick={() => setSel(sel ? null : new Set())}>
            {sel ? "Cancelar" : "Selecionar"}
          </button>
        )}
      </div>

      {!itens && !error && <div className="loading">Carregando…</div>}
      {itens?.length === 0 && (
        <div className="vazio">
          <p>{porViews ? "As views aparecem aqui depois da primeira consulta do dia." : atual.vazio}</p>
          {grupo === "fila" && (
            <button type="button" className="btn primary" onClick={() => irPara("/aprovar")}>
              Agendar vídeos
            </button>
          )}
        </div>
      )}

      {dias.map((posts) => (
        <section key={posts[0].publication_id} className="dia">
          {!porViews && (
            <h2>
              {nomeDia(new Date(posts[0].quando))} <span>{posts.length}</span>
              <TotalViews posts={posts} />
            </h2>
          )}
          <div className="posts">
            {posts.map((p) => (
              <PostTile
                key={p.publication_id}
                item={p}
                comData={porViews}
                selecionado={sel && editavel(p.status) ? sel.has(p.publication_id) : undefined}
                onOpen={() => (sel && editavel(p.status) ? alternar(p.publication_id) : setAberto(p))}
              />
            ))}
          </div>
        </section>
      ))}

      {temMais && (
        <button type="button" className="btn mais" onClick={() => setLimite((l) => l + 60)}>
          Ver mais
        </button>
      )}
      {itens && (
        <button type="button" className="linkbtn discreto" onClick={() => setRegistro(true)}>
          Registro técnico
        </button>
      )}

      {sel && sel.size > 0 && (
        <div className="lote">
          <span>{sel.size}</span>
          <button type="button" className="btn primary" disabled={busy} onClick={() => emLote(true)}>
            <Send size={16} aria-hidden="true" /> Postar agora
          </button>
          <button type="button" className="btn danger" disabled={busy} onClick={() => emLote(false)}>
            <Trash2 size={16} aria-hidden="true" /> Tirar
          </button>
        </div>
      )}
      {aberto && <PostSheet item={aberto} onClose={() => setAberto(null)} onChange={recarregar} />}
      {registro && <Registro onClose={() => setRegistro(false)} />}
    </>
  );
}
