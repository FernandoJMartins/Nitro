import { useEffect, useState } from "react";
import { ArrowLeft, ChevronRight, ClipboardPaste, Copy, Download, Ellipsis, MessageSquareText, Plus, Share2, Sparkles, Trash2 } from "lucide-react";
import { ConfirmDialog, DropdownMenu, ErrorBanner, MenuItem, Modal, NameDialog } from "./Dialog";
import {
  bulkSavePhrases,
  createPhrase,
  createPhraseType,
  deletePhrase,
  deletePhraseType,
  generateAI,
  importPhraseType,
  importPhrases,
  listPhraseTypes,
  listPhrases,
  sharePhraseType,
  type Phrase,
  type PhraseType,
} from "./api";

const nFrases = (n: number) => (n === 1 ? "1 frase" : `${n} frases`);
// no computador os tipos e as frases ficam lado a lado: já abre o primeiro
const telaLarga = () => window.matchMedia("(min-width: 900px)").matches;

function ShareDialog({ nome, slug, total, onClose }: { nome: string; slug: string; total: number; onClose: () => void }) {
  const [copiado, setCopiado] = useState(false);
  async function copiar() {
    try {
      await navigator.clipboard.writeText(slug);
      setCopiado(true);
    } catch {
      /* sem permissão: dá para copiar à mão */
    }
  }
  return (
    <Modal title={`Compartilhar ${nome}`} onClose={onClose}>
      <p className="modal-text">Quem importar este código recebe uma cópia: {nFrases(total)}.</p>
      <div className="share-code">
        <code>{slug}</code>
        <button type="button" className="btn primary" onClick={copiar}>
          <Copy size={16} aria-hidden="true" /> {copiado ? "Copiado" : "Copiar"}
        </button>
      </div>
    </Modal>
  );
}

function ColarDialog({ tipo, onClose, onSalvo }: { tipo: PhraseType; onClose: () => void; onSalvo: () => void }) {
  const [texto, setTexto] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [feito, setFeito] = useState<string | null>(null);
  const qtd = texto
    .split(/[;\n]/)
    .map((t) => t.trim().replace(/^"|"$/g, "").trim())
    .filter(Boolean).length;

  async function salvar() {
    setBusy(true);
    setError(null);
    try {
      const r = await importPhrases(tipo.id, texto);
      onSalvo();
      if (!r.repetidas) return onClose();
      setTexto("");
      setFeito(`${nFrases(r.criadas)} adicionadas. ${r.repetidas} já existiam.`);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="Colar várias frases" onClose={onClose}>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {feito && <p className="notice-ok">{feito}</p>}
      <label className="field">
        Uma por linha, ou separadas por ;
        <textarea
          rows={8}
          autoFocus
          value={texto}
          onChange={(e) => {
            setTexto(e.target.value);
            setFeito(null);
          }}
        />
      </label>
      <div className="modal-actions">
        <button type="button" className="btn primary" disabled={!qtd || busy} onClick={salvar}>
          {busy ? "Adicionando…" : qtd ? `Adicionar ${nFrases(qtd)}` : "Adicionar"}
        </button>
      </div>
    </Modal>
  );
}

function IADialog({ tipo, onClose, onSalvo }: { tipo: PhraseType; onClose: () => void; onSalvo: () => void }) {
  const [qtd, setQtd] = useState(5);
  const [extra, setExtra] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [frases, setFrases] = useState<string[]>([]);
  const [sel, setSel] = useState<Set<number>>(new Set());

  async function executar(acao: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await acao();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  const gerar = () =>
    executar(async () => {
      const r = await generateAI(tipo.id, qtd, extra || undefined);
      setFrases(r.frases);
      setSel(new Set(r.frases.map((_, i) => i)));
    });
  const salvar = () =>
    executar(async () => {
      await bulkSavePhrases(tipo.id, frases.filter((_, i) => sel.has(i)));
      onSalvo();
      onClose();
    });

  return (
    <Modal
      title="Gerar com IA"
      onClose={onClose}
      scroll
      footer={
        frases.length > 0 ? (
          <>
            <button type="button" className="btn" disabled={busy} onClick={gerar}>
              {busy ? "Gerando…" : "Gerar outras"}
            </button>
            <button type="button" className="btn primary" disabled={busy || !sel.size} onClick={salvar}>
              Salvar {sel.size > 0 && nFrases(sel.size)}
            </button>
          </>
        ) : (
          <button type="button" className="btn primary" disabled={busy} onClick={gerar}>
            <Sparkles size={16} aria-hidden="true" /> {busy ? "Gerando…" : "Gerar"}
          </button>
        )
      }
    >
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {frases.length === 0 ? (
        <div className="form">
          <p className="modal-text">A IA escreve no estilo das frases que você já tem em {tipo.nome}.</p>
          <label className="field">
            Quantas
            <input type="number" min={1} max={20} value={qtd} onChange={(e) => setQtd(Number(e.target.value))} />
          </label>
          <label className="field">
            Instrução (opcional)
            <input value={extra} placeholder="Ex.: mais curtas" onChange={(e) => setExtra(e.target.value)} />
          </label>
        </div>
      ) : (
        <div className="suggestions">
          {frases.map((f, i) => (
            <label key={i} className={sel.has(i) ? "sugg picked" : "sugg"}>
              <input
                type="checkbox"
                checked={sel.has(i)}
                onChange={() =>
                  setSel((s) => {
                    const n = new Set(s);
                    n.has(i) ? n.delete(i) : n.add(i);
                    return n;
                  })
                }
              />
              {f}
            </label>
          ))}
        </div>
      )}
    </Modal>
  );
}

type Dialogo =
  | { kind: "novo" | "importar" | "colar" | "ia" }
  | { kind: "apagar"; tipo: PhraseType }
  | { kind: "share"; nome: string; slug: string; total: number }
  | null;

export default function Phrases() {
  const [types, setTypes] = useState<PhraseType[] | null>(null);
  const [selId, setSelId] = useState<number | null>(null);
  const [phrases, setPhrases] = useState<Phrase[] | null>(null);
  const [nova, setNova] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [dialogo, setDialogo] = useState<Dialogo>(null);
  const atual = types?.find((t) => t.id === selId) ?? null;

  async function loadTypes(abrir?: number) {
    try {
      const t = await listPhraseTypes();
      setTypes(t);
      setSelId((s) => abrir ?? (t.some((x) => x.id === s) ? s : telaLarga() ? (t[0]?.id ?? null) : null));
    } catch (e) {
      setError(e);
    }
  }
  useEffect(() => {
    loadTypes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    setPhrases(null);
    if (selId === null) return;
    let vivo = true;
    listPhrases(selId).then((p) => vivo && setPhrases(p)).catch((e) => vivo && setError(e));
    return () => {
      vivo = false;
    };
  }, [selId]);

  async function recarregar() {
    if (selId === null) return;
    await Promise.all([listPhrases(selId).then(setPhrases), loadTypes()]).catch(setError);
  }
  async function executar(acao: () => Promise<unknown>) {
    setError(null);
    try {
      await acao();
    } catch (e) {
      setError(e);
    }
  }

  const adicionar = () =>
    nova.trim() &&
    selId !== null &&
    executar(async () => {
      await createPhrase(selId, nova.trim());
      setNova("");
      await recarregar();
    });

  return (
    <>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {types === null && !error && <div className="loading">Carregando…</div>}
      <div className={`frases${atual ? " aberto" : ""}`}>
        <div className="frases-tipos">
          <div className="barra">
            <button type="button" className="btn" onClick={() => setDialogo({ kind: "importar" })}>
              <Download size={16} aria-hidden="true" /> Importar
            </button>
            <button type="button" className="btn primary" onClick={() => setDialogo({ kind: "novo" })}>
              <Plus size={16} aria-hidden="true" /> Tipo
            </button>
          </div>
          {types?.length === 0 && (
            <div className="vazio">
              <MessageSquareText size={36} strokeWidth={1.25} aria-hidden="true" />
              <p>Frases são os textos que aparecem dentro dos vídeos. Crie um tipo para começar, como FLIRT.</p>
            </div>
          )}
          <ul className="linhas">
            {types?.map((t) => (
              <li key={t.id} className={t.id === selId ? "on" : ""}>
                <button type="button" onClick={() => setSelId(t.id)} aria-current={t.id === selId || undefined}>
                  <span className="corta">{t.nome}</span>
                  <small>{t.total}</small>
                  <ChevronRight size={18} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </div>

        {atual && (
          <div className="frases-lista">
            <div className="topo">
              <button type="button" className="iconbtn so-celular" aria-label="Voltar para os tipos" onClick={() => setSelId(null)}>
                <ArrowLeft size={22} />
              </button>
              <h2>{atual.nome}</h2>
              <DropdownMenu
                trigger={({ toggle }) => (
                  <button type="button" className="iconbtn" aria-label="Opções do tipo" onClick={toggle}>
                    <Ellipsis size={22} />
                  </button>
                )}
              >
                {(close) => (
                  <>
                    <MenuItem
                      onClick={() => {
                        close();
                        executar(async () => {
                          const r = await sharePhraseType(atual.id);
                          setDialogo({ kind: "share", nome: atual.nome, slug: r.slug, total: r.total_frases });
                        });
                      }}
                    >
                      <Share2 size={16} /> Compartilhar
                    </MenuItem>
                    <MenuItem
                      danger
                      onClick={() => {
                        close();
                        setDialogo({ kind: "apagar", tipo: atual });
                      }}
                    >
                      <Trash2 size={16} /> Excluir tipo
                    </MenuItem>
                  </>
                )}
              </DropdownMenu>
            </div>
            <form
              className="nova-frase"
              onSubmit={(e) => {
                e.preventDefault();
                adicionar();
              }}
            >
              <input placeholder="Nova frase" aria-label="Nova frase" value={nova} onChange={(e) => setNova(e.target.value)} />
              <button type="submit" className="btn primary" aria-label="Adicionar frase" disabled={!nova.trim()}>
                <Plus size={20} aria-hidden="true" />
              </button>
            </form>
            <div className="duas">
              <button type="button" className="btn" onClick={() => setDialogo({ kind: "colar" })}>
                <ClipboardPaste size={16} aria-hidden="true" /> Colar várias
              </button>
              <button type="button" className="btn" onClick={() => setDialogo({ kind: "ia" })}>
                <Sparkles size={16} aria-hidden="true" /> Gerar com IA
              </button>
            </div>
            {phrases === null && <div className="loading">Carregando…</div>}
            {phrases?.length === 0 && <div className="vazio">Nenhuma frase ainda.</div>}
            <ul className="linhas">
              {phrases?.map((p) => (
                <li key={p.id}>
                  <div>
                    <span>{p.texto}</span>
                  </div>
                  <button
                    type="button"
                    className="iconbtn perigo"
                    aria-label={`Excluir a frase: ${p.texto}`}
                    onClick={() =>
                      executar(async () => {
                        await deletePhrase(p.id);
                        await recarregar();
                      })
                    }
                  >
                    <Trash2 size={18} />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {dialogo?.kind === "novo" && (
        <NameDialog
          title="Novo tipo de frase"
          initial=""
          confirmLabel="Criar"
          placeholder="Ex.: FLIRT"
          taken={(types ?? []).map((t) => t.nome)}
          transform={(s) => s.toUpperCase()}
          onConfirm={(nome) =>
            executar(async () => {
              const t = await createPhraseType(nome.toUpperCase());
              setDialogo(null);
              await loadTypes(t.id);
            })
          }
          onClose={() => setDialogo(null)}
        />
      )}
      {dialogo?.kind === "importar" && (
        <NameDialog
          title="Importar frases"
          initial=""
          confirmLabel="Importar"
          placeholder="Código que você recebeu"
          onConfirm={(slug) =>
            executar(async () => {
              const t = await importPhraseType(slug);
              setDialogo(null);
              await loadTypes(t.id);
            })
          }
          onClose={() => setDialogo(null)}
        />
      )}
      {dialogo?.kind === "apagar" && (
        <ConfirmDialog
          title={`Excluir ${dialogo.tipo.nome}?`}
          confirmLabel="Excluir"
          message={`${nFrases(dialogo.tipo.total)} deste tipo também serão excluídas. Isso não pode ser desfeito.`}
          onConfirm={() =>
            executar(async () => {
              await deletePhraseType(dialogo.tipo.id);
              setDialogo(null);
              setSelId(null);
              await loadTypes();
            })
          }
          onClose={() => setDialogo(null)}
        />
      )}
      {dialogo?.kind === "share" && <ShareDialog {...dialogo} onClose={() => setDialogo(null)} />}
      {dialogo?.kind === "colar" && atual && <ColarDialog tipo={atual} onClose={() => setDialogo(null)} onSalvo={recarregar} />}
      {dialogo?.kind === "ia" && atual && <IADialog tipo={atual} onClose={() => setDialogo(null)} onSalvo={recarregar} />}
    </>
  );
}
