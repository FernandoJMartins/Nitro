import { useEffect, useMemo, useState, type DragEvent } from "react";
import { ChevronLeft, ChevronRight, Eye } from "lucide-react";
import { ErrorBanner } from "./Dialog";
import { PostSheet, PostTile, Thumb, TotalViews, chaveDia, hora, movivel, nomeDia, situacao } from "./posts";
import { contentThumbUrl, getCalendar, reschedulePublication, type CalendarItem } from "./api";

type View = "mes" | "semana";
const DIAS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];

const zerar = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const somar = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/** Faixa do dia: proporção de postados, falhas e na fila. */
function Faixa({ posts }: { posts: CalendarItem[] }) {
  const ok = posts.filter((p) => situacao(p) === "ok").length;
  const falha = posts.filter((p) => situacao(p) === "falha").length;
  const fila = posts.length - ok - falha;
  return (
    <span className="faixa">
      {ok > 0 && <i className="b-ok" style={{ flex: ok }} />}
      {falha > 0 && <i className="b-falha" style={{ flex: falha }} />}
      {fila > 0 && <i className="b-fila" style={{ flex: fila }} />}
    </span>
  );
}

/** Junta posts próximos (mesma faixa de 2h) para as capas não se cobrirem. */
function agrupar(posts: CalendarItem[]): CalendarItem[][] {
  const m = new Map<number, CalendarItem[]>();
  for (const p of posts) {
    const k = Math.floor(new Date(p.scheduled_at).getHours() / 2);
    m.set(k, [...(m.get(k) ?? []), p]);
  }
  return [...m.values()];
}

export default function Calendar() {
  const [view, setView] = useState<View>("mes");
  const [dia, setDia] = useState(() => zerar(new Date()));
  const [itens, setItens] = useState<CalendarItem[]>([]);
  const [aberto, setAberto] = useState<CalendarItem | null>(null);
  const [alvo, setAlvo] = useState<string | null>(null); // dia sob o post sendo arrastado
  const [error, setError] = useState<unknown>(null);
  const [versao, setVersao] = useState(0);
  const recarregar = () => setVersao((v) => v + 1);

  const mes = dia.getFullYear() * 12 + dia.getMonth();
  const dias = useMemo(() => {
    const semana = somar(dia, -dia.getDay());
    if (view === "semana") return Array.from({ length: 7 }, (_, i) => somar(semana, i));
    const primeiro = new Date(dia.getFullYear(), dia.getMonth(), 1);
    const ultimo = new Date(dia.getFullYear(), dia.getMonth() + 1, 0);
    const n = Math.ceil((primeiro.getDay() + ultimo.getDate()) / 7) * 7;
    return Array.from({ length: n }, (_, i) => somar(primeiro, i - primeiro.getDay()));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, view === "mes" ? mes : chaveDia(somar(dia, -dia.getDay()))]);

  useEffect(() => {
    let vivo = true;
    getCalendar(dias[0].toISOString(), somar(dias[dias.length - 1], 1).toISOString())
      .then((x) => vivo && setItens(x.filter((i) => i.status !== "CANCELLED")))
      .catch((e) => vivo && setError(e));
    return () => {
      vivo = false;
    };
  }, [dias, versao]);

  const porDia = useMemo(() => {
    const m = new Map<string, CalendarItem[]>();
    for (const i of itens) {
      const k = chaveDia(new Date(i.scheduled_at));
      m.set(k, [...(m.get(k) ?? []), i]);
    }
    return m;
  }, [itens]);

  const hoje = chaveDia(new Date());
  const doDia = porDia.get(chaveDia(dia)) ?? [];
  const mover = (n: number) => setDia(view === "mes" ? new Date(dia.getFullYear(), dia.getMonth() + n, 1) : somar(dia, n * 7));
  const mesNome = dia.toLocaleDateString("pt-BR", { month: "long", year: "numeric" }).replace(" de ", " ");
  const titulo =
    view === "mes"
      ? mesNome[0].toUpperCase() + mesNome.slice(1)
      : `${dias[0].getDate()} a ${dias[6].toLocaleDateString("pt-BR", { day: "numeric", month: "short" }).replace(".", "")}`;

  const arrastar = (p: CalendarItem) => (e: DragEvent) => {
    e.dataTransfer.setData("text/plain", String(p.publication_id));
    e.dataTransfer.effectAllowed = "move";
  };

  /** Solta no dia: mês mantém a hora; semana usa a posição na linha (de 15 em 15 min). */
  function soltar(e: DragEvent, d: Date, minutos: number | null) {
    e.preventDefault();
    setAlvo(null);
    const p = itens.find((i) => i.publication_id === Number(e.dataTransfer.getData("text/plain")));
    if (!p || !movivel(p.status)) return;
    const de = new Date(p.scheduled_at);
    const min = minutos ?? de.getHours() * 60 + de.getMinutes();
    const novo = new Date(d.getFullYear(), d.getMonth(), d.getDate(), 0, min);
    reschedulePublication(p.publication_id, novo.toISOString()).catch(setError).finally(recarregar);
  }
  const sobre = (k: string) => ({
    onDragOver: (e: DragEvent) => {
      e.preventDefault();
      if (alvo !== k) setAlvo(k);
    },
    onDragLeave: () => setAlvo(null),
  });

  return (
    <>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <div className="barra cal-barra">
        <div className="cal-nav">
          <button type="button" className="iconbtn" aria-label={view === "mes" ? "Mês anterior" : "Semana anterior"} onClick={() => mover(-1)}>
            <ChevronLeft size={20} />
          </button>
          <h2>{titulo}</h2>
          <button type="button" className="iconbtn" aria-label={view === "mes" ? "Próximo mês" : "Próxima semana"} onClick={() => mover(1)}>
            <ChevronRight size={20} />
          </button>
        </div>
        {chaveDia(dia) !== hoje && (
          <button type="button" className="linkbtn" onClick={() => setDia(zerar(new Date()))}>
            Hoje
          </button>
        )}
        <div className="seg" role="group" aria-label="Visualização">
          {(["mes", "semana"] as const).map((v) => (
            <button key={v} type="button" className={`seg-btn${v === view ? " active" : ""}`} aria-pressed={v === view} onClick={() => setView(v)}>
              {v === "mes" ? "Mês" : "Semana"}
            </button>
          ))}
        </div>
      </div>

      <div className="cal">
        <div>
          {view === "mes" ? (
            <div className="mosaico">
              {DIAS.map((d) => (
                <span key={d} className="mosaico-cab">
                  {d}
                </span>
              ))}
              {dias.map((d) => {
                const k = chaveDia(d);
                const posts = porDia.get(k) ?? [];
                return (
                  <button
                    key={k}
                    type="button"
                    className={`quadro${posts.length ? " cheio" : ""}${k === hoje ? " hoje" : ""}${k === chaveDia(dia) ? " sel" : ""}${d.getMonth() !== dia.getMonth() ? " fora" : ""}${alvo === k ? " alvo" : ""}`}
                    aria-pressed={k === chaveDia(dia)}
                    aria-label={`${d.toLocaleDateString("pt-BR", { day: "numeric", month: "long" })}: ${posts.length} ${posts.length === 1 ? "post" : "posts"}`}
                    onClick={() => setDia(d)}
                    {...sobre(k)}
                    onDrop={(e) => soltar(e, d, null)}
                  >
                    {posts.length > 0 && <Thumb src={contentThumbUrl(posts[0].content_id)} />}
                    <b>{d.getDate()}</b>
                    <TotalViews posts={posts} className="quadro-views" />
                    {posts.length > 1 && <em>{posts.length}</em>}
                    {posts.length > 0 && <Faixa posts={posts} />}
                  </button>
                );
              })}
            </div>
          ) : (
            <div className="raias">
              <div className="raias-horas" aria-hidden="true">
                {[0, 6, 12, 18].map((h) => (
                  <span key={h}>{h}h</span>
                ))}
              </div>
              {dias.map((d) => {
                const k = chaveDia(d);
                return (
                  <div key={k} className={`raia${k === hoje ? " hoje" : ""}${k === chaveDia(dia) ? " sel" : ""}${alvo === k ? " alvo" : ""}`}>
                    <button type="button" className="raia-dia" onClick={() => setDia(d)} aria-pressed={k === chaveDia(dia)}>
                      {DIAS[d.getDay()]}
                      <b>{d.getDate()}</b>
                      <TotalViews posts={porDia.get(k) ?? []} className="raia-views" />
                    </button>
                    <div
                      className="raia-trilho"
                      onClick={() => setDia(d)}
                      {...sobre(k)}
                      onDrop={(e) => {
                        const r = e.currentTarget.getBoundingClientRect();
                        const min = Math.round((((e.clientX - r.left) / r.width) * 1440) / 15) * 15;
                        soltar(e, d, Math.max(0, Math.min(1425, min)));
                      }}
                    >
                      {agrupar(porDia.get(k) ?? []).map((g) => {
                        const t = new Date(g[0].scheduled_at);
                        const so = g.length === 1 ? g[0] : null;
                        return (
                          <button
                            key={g[0].publication_id}
                            type="button"
                            className="raia-post"
                            style={{ left: `min(${((t.getHours() * 60 + t.getMinutes()) / 1440) * 100}%, 100% - var(--raia-w))` }}
                            draggable={!!so && movivel(so.status)}
                            onDragStart={so ? arrastar(so) : undefined}
                            aria-label={so ? `${hora(so.scheduled_at)}, @${so.account_username}` : `${g.length} posts a partir de ${hora(g[0].scheduled_at)}`}
                            title={so ? `${hora(so.scheduled_at)} @${so.account_username}` : `${g.length} posts`}
                            onClick={(e) => {
                              e.stopPropagation();
                              setDia(d);
                              if (so) setAberto(so);
                            }}
                          >
                            <Thumb src={contentThumbUrl(g[0].content_id)} />
                            {!so && <em>{g.length}</em>}
                            <Faixa posts={g} />
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          <div className="legenda">
            <span>
              <i className="b-ok" /> Postado
            </span>
            <span>
              <i className="b-falha" /> Falhou
            </span>
            <span>
              <i className="b-fila" /> Na fila
            </span>
            {itens.some((p) => p.views !== null) && (
              <span>
                <Eye size={14} aria-hidden="true" /> Views do dia
              </span>
            )}
            <span className="so-mouse">Arraste um post para mudar o dia</span>
          </div>
        </div>

        <section className="cal-dia">
          <h2>
            {nomeDia(dia)} <span>{doDia.length || ""}</span>
            <TotalViews posts={doDia} />
          </h2>
          {doDia.length === 0 ? (
            <div className="vazio">Nada neste dia.</div>
          ) : (
            <div className="posts">
              {doDia.map((p) => (
                <PostTile key={p.publication_id} item={p} onOpen={() => setAberto(p)} draggable={movivel(p.status)} onDragStart={arrastar(p)} />
              ))}
            </div>
          )}
        </section>
      </div>
      {aberto && <PostSheet item={aberto} onClose={() => setAberto(null)} onChange={recarregar} />}
    </>
  );
}
