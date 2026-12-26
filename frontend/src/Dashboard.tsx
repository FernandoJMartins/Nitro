import { useEffect, useState } from "react";
import { AlertTriangle, CalendarPlus, ChevronRight, Heart } from "lucide-react";
import { ErrorBanner } from "./Dialog";
import { irPara } from "./nav";
import { PostSheet, PostTile, Thumb, chaveDia, curto, hora, nViews, nomeDia, quandoFoi } from "./posts";
import { contentThumbUrl, getOverview, type CalendarItem, type Overview } from "./api";

const SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;
const resumo = (ok: number, falhas: number) =>
  plural(ok, "postado", "postados") + (falhas ? `, ${plural(falhas, "falha", "falhas")}` : "");
const pct = (ok: number, falhas: number) => (ok + falhas ? Math.round((ok / (ok + falhas)) * 100) : null);

function Bloco({ titulo, leitura, children }: { titulo: string; leitura?: string; children: React.ReactNode }) {
  return (
    <section className="bloco">
      <header>
        <h2>{titulo}</h2>
        {leitura && <span aria-live="polite">{leitura}</span>}
      </header>
      {children}
    </section>
  );
}

/** O dia num anel: quanto já saiu, quanto falhou e quanto ainda falta. */
function Hoje({ hoje }: { hoje: Overview["hoje"] }) {
  const total = hoje.postados + hoje.falhas + hoje.na_fila;
  const R = 52;
  const C = 2 * Math.PI * R;
  let inicio = 0;
  const partes = [
    { cls: "c-ok", n: hoje.postados },
    { cls: "c-falha", n: hoje.falhas },
  ].map((p) => {
    const tam = total ? (p.n / total) * C : 0;
    const arco = { ...p, tam, inicio };
    inicio += tam;
    return arco;
  });
  const taxa = pct(hoje.postados, hoje.falhas);
  return (
    <section className="bloco hoje" aria-label="Hoje">
      <div className="anel">
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r={R} className="anel-trilho" />
          {partes.map(
            (p) =>
              p.n > 0 && (
                <circle
                  key={p.cls}
                  cx="60"
                  cy="60"
                  r={R}
                  className={p.cls}
                  strokeDasharray={`${Math.max(p.tam - (p.tam < C ? 2 : 0), 1)} ${C}`}
                  strokeDashoffset={-p.inicio}
                />
              )
          )}
        </svg>
        <div>
          <strong>{hoje.postados}</strong>
          <span>{hoje.postados === 1 ? "postado" : "postados"} hoje</span>
        </div>
      </div>
      <dl className="hoje-nums">
        <div>
          <dt>Sucesso</dt>
          <dd>{taxa === null ? "–" : `${taxa}%`}</dd>
        </div>
        <div>
          <dt>
            <i className="b-falha" /> Falhas
          </dt>
          <dd>{hoje.falhas}</dd>
        </div>
        <div>
          <dt>
            <i className="b-fila" /> Ainda saem
          </dt>
          <dd>{hoje.na_fila}</dd>
        </div>
      </dl>
    </section>
  );
}

function PorDia({ dados }: { dados: Overview["por_dia"] }) {
  const [foco, setFoco] = useState<number | null>(null);
  const max = Math.max(1, ...dados.map((d) => d.postados + d.falhas));
  const ok = dados.reduce((s, d) => s + d.postados, 0);
  const falhas = dados.reduce((s, d) => s + d.falhas, 0);
  const data = (dia: string) => new Date(`${dia}T12:00`);
  const curta = (dia: string) => data(dia).toLocaleDateString("pt-BR", { day: "numeric", month: "short" }).replace(" de ", " ").replace(".", "");
  const f = foco === null ? null : dados[foco];
  return (
    <Bloco titulo="Posts por dia" leitura={f ? `${curta(f.dia)}: ${resumo(f.postados, f.falhas)}` : resumo(ok, falhas)}>
      <div className="colunas" onMouseLeave={() => setFoco(null)}>
        <span className="colunas-max">{max}</span>
        {dados.map((d, i) => (
          <button
            key={d.dia}
            type="button"
            className={foco === i ? "on" : ""}
            onMouseEnter={() => setFoco(i)}
            onFocus={() => setFoco(i)}
            onClick={() => setFoco(i)}
            aria-label={`${curta(d.dia)}: ${resumo(d.postados, d.falhas)}`}
          >
            {d.falhas > 0 && <i className="b-falha" style={{ height: `${(d.falhas / max) * 100}%` }} />}
            {d.postados > 0 && <i className="b-ok" style={{ height: `${(d.postados / max) * 100}%` }} />}
          </button>
        ))}
      </div>
      <div className="eixo">
        <span>{curta(dados[0].dia)}</span>
        <span>hoje</span>
      </div>
      <Legenda />
    </Bloco>
  );
}

const Legenda = () => (
  <div className="legenda">
    <span>
      <i className="b-ok" /> Postados
    </span>
    <span>
      <i className="b-falha" /> Falhas
    </span>
  </div>
);

/** Dia x hora. Mostra quanto se posta em cada horário ou quanto cada horário rende em views. */
function Calor({ posts, views }: { posts: number[][]; views: (number | null)[][] }) {
  const [foco, setFoco] = useState<[number, number] | null>(null);
  const [modo, setModo] = useState<"posts" | "views">("posts");
  const temViews = views.flat().some((n) => n !== null);
  const porViews = modo === "views" && temViews;
  const dados: (number | null)[][] = porViews ? views : posts;
  const valor = ([d, h]: [number, number]) => dados[d][h] ?? 0;
  const max = Math.max(0, ...dados.flat().map((n) => n ?? 0));
  let pico: [number, number] = [0, 0];
  dados.forEach((l, d) => l.forEach((n, h) => (n ?? 0) > valor(pico) && (pico = [d, h])));
  const nome = ([d, h]: [number, number]) => `${SEMANA[d]}, ${h}h`;
  const nivel = (n: number | null) => (!n ? 0 : Math.ceil((n / max) * 5));
  const ler = (p: [number, number]) =>
    porViews ? (posts[p[0]][p[1]] ? `média de ${nViews(valor(p))}` : "nenhum post") : plural(valor(p), "post", "posts");
  const leitura = foco ? `${nome(foco)}: ${ler(foco)}` : max ? `${porViews ? "Rende mais" : "Pico"}: ${nome(pico)}` : undefined;
  return (
    <Bloco titulo={porViews ? "Quando você tem mais views" : "Quando seus posts saem"} leitura={leitura}>
      <div className="calor" role="img" aria-label={`Mapa de calor por dia e hora. ${leitura ?? "Sem posts no período"}.`} onMouseLeave={() => setFoco(null)}>
        {dados.map((linha, d) => (
          <div key={d} className="calor-linha">
            <span>{SEMANA[d]}</span>
            {linha.map((n, h) => (
              <i
                key={h}
                className={`n${nivel(n)}${foco && foco[0] === d && foco[1] === h ? " on" : ""}`}
                onMouseEnter={() => setFoco([d, h])}
                onClick={() => setFoco([d, h])}
              />
            ))}
          </div>
        ))}
        <div className="calor-horas">
          {[0, 6, 12, 18].map((h) => (
            <span key={h}>{h}h</span>
          ))}
        </div>
      </div>
      <div className="calor-pe">
        {temViews && (
          <div className="seg" role="group" aria-label="Mostrar no mapa">
            {(["posts", "views"] as const).map((m) => (
              <button key={m} type="button" className={`seg-btn${m === modo ? " active" : ""}`} aria-pressed={m === modo} onClick={() => setModo(m)}>
                {m === "posts" ? "Posts" : "Views"}
              </button>
            ))}
          </div>
        )}
        <div className="legenda calor-legenda">
          menos {[0, 1, 2, 3, 4, 5].map((n) => <i key={n} className={`n${n}`} />)} mais
        </div>
      </div>
    </Bloco>
  );
}

/** O vídeo mais visto em destaque e os seguintes em miniatura. */
function TopVideo({ top, onOpen }: { top: CalendarItem[]; onOpen: (p: CalendarItem) => void }) {
  const [primeiro, ...resto] = top;
  return (
    <section className="bloco top-video">
      <header>
        <h2>Top vídeo</h2>
        <button type="button" className="linkbtn" onClick={() => irPara("/publicacao?ver=views")}>
          Ver ranking <ChevronRight size={16} aria-hidden="true" />
        </button>
      </header>
      <button type="button" className="top-1" onClick={() => onOpen(primeiro)}>
        <Thumb src={contentThumbUrl(primeiro.content_id)} />
        <span>
          <strong>{curto(primeiro.views ?? 0)}</strong>
          <span>views</span>
          <b className="corta">@{primeiro.account_username}</b>
          <small>
            {nomeDia(new Date(primeiro.quando)).split(",")[0]}, {hora(primeiro.quando)}
          </small>
          <small className="top-curtidas">
            <Heart size={14} aria-hidden="true" /> {curto(primeiro.curtidas ?? 0)}
          </small>
        </span>
      </button>
      {resto.length > 0 && (
        <ol className="top-resto" start={2}>
          {resto.map((p, i) => (
            <li key={p.publication_id}>
              <button type="button" onClick={() => onOpen(p)} aria-label={`${i + 2}º: ${nViews(p.views ?? 0)}, @${p.account_username}`}>
                <Thumb src={contentThumbUrl(p.content_id)} />
                <em>{i + 2}</em>
                <strong>{curto(p.views ?? 0)}</strong>
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function Views({ dados }: { dados: Overview["views"] }) {
  const [todos, setTodos] = useState(false);
  const max = Math.max(1, ...dados.por_conta.map((c) => c.views));
  return (
    <section className="bloco views">
      <header>
        <h2>Views</h2>
        {dados.atualizado_em && <span>Atualizado {quandoFoi(dados.atualizado_em)}</span>}
      </header>
      <div className="views-total">
        <strong title={dados.total.toLocaleString("pt-BR")}>{curto(dados.total)}</strong>
        <span>
          em {plural(dados.videos, "vídeo", "vídeos")}, média de {curto(Math.round(dados.total / dados.videos))} por vídeo
        </span>
      </div>
      <ul className="barras">
        {(todos ? dados.por_conta : dados.por_conta.slice(0, 5)).map((c) => (
          <li key={c.username} title={`${c.views.toLocaleString("pt-BR")} views em ${plural(c.videos, "vídeo", "vídeos")}`}>
            <span>@{c.username}</span>
            <b>{curto(c.views)}</b>
            <div>{c.views > 0 && <i className="b-ok" style={{ width: `${(c.views / max) * 100}%` }} />}</div>
          </li>
        ))}
      </ul>
      {dados.por_conta.length > 5 && (
        <button type="button" className="linkbtn" onClick={() => setTodos(!todos)}>
          {todos ? "Ver menos" : `Ver todos (${dados.por_conta.length})`}
        </button>
      )}
    </section>
  );
}

function PorPerfil({ dados }: { dados: Overview["por_conta"] }) {
  const [todos, setTodos] = useState(false);
  const max = Math.max(1, ...dados.map((c) => c.postados + c.falhas));
  return (
    <Bloco titulo="Sucesso por perfil">
      <ul className="barras">
        {(todos ? dados : dados.slice(0, 5)).map((c) => (
          <li key={c.username} title={resumo(c.postados, c.falhas)}>
            <span>@{c.username}</span>
            <b>{pct(c.postados, c.falhas)}% de sucesso</b>
            <div>
              {c.postados > 0 && <i className="b-ok" style={{ width: `${(c.postados / max) * 100}%` }} />}
              {c.falhas > 0 && <i className="b-falha" style={{ width: `${(c.falhas / max) * 100}%` }} />}
            </div>
          </li>
        ))}
      </ul>
      {dados.length > 5 && (
        <button type="button" className="linkbtn" onClick={() => setTodos(!todos)}>
          {todos ? "Ver menos" : `Ver todos (${dados.length})`}
        </button>
      )}
    </Bloco>
  );
}

function Motivos({ dados }: { dados: Overview["motivos"] }) {
  const max = Math.max(...dados.map((m) => m.total));
  return (
    <Bloco titulo="Por que falhou">
      <ul className="barras">
        {dados.map((m) => (
          <li key={m.motivo}>
            <span>{m.motivo}</span>
            <b>{m.total}</b>
            <div>
              <i className="b-falha" style={{ width: `${(m.total / max) * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </Bloco>
  );
}

export default function Dashboard() {
  const [dias, setDias] = useState(30);
  const [d, setD] = useState<Overview | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [aberto, setAberto] = useState<CalendarItem | null>(null);

  function carregar() {
    getOverview(dias).then(setD).catch(setError);
  }
  useEffect(() => {
    let vivo = true;
    const load = () => getOverview(dias).then((x) => vivo && setD(x)).catch((e) => vivo && setError(e));
    load();
    const id = setInterval(load, 30000);
    return () => {
      vivo = false;
      clearInterval(id);
    };
  }, [dias]);

  if (!d)
    return error ? <ErrorBanner error={error} onClose={() => setError(null)} /> : <div className="loading">Carregando…</div>;

  if (d.contas === 0)
    return (
      <div className="vazio">
        <p>Conecte um perfil do Instagram para começar a postar.</p>
        <button type="button" className="btn primary" onClick={() => irPara("/contas")}>
          Conectar perfil
        </button>
      </div>
    );

  const temDados = d.por_conta.length > 0;
  const proxDia = d.proximos[0] && new Date(d.proximos[0].scheduled_at);
  return (
    <div className="dash">
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {d.atencao.length > 0 && (
        <button type="button" className="aviso" onClick={() => irPara("/contas")}>
          <AlertTriangle size={20} aria-hidden="true" />
          <span>
            {d.atencao.length === 1 ? (
              <>
                <strong>@{d.atencao[0].username}</strong> parou de postar: {d.atencao[0].motivo.toLowerCase()}
              </>
            ) : (
              <>
                <strong>{d.atencao.length} perfis</strong> pararam de postar
              </>
            )}
          </span>
          <b>Resolver</b>
        </button>
      )}

      <Hoje hoje={d.hoje} />

      <section className="bloco proximos">
        <header>
          <h2>Próximos posts</h2>
          {proxDia ? (
            <button type="button" className="linkbtn" onClick={() => irPara("/publicacao")}>
              Ver fila <ChevronRight size={16} aria-hidden="true" />
            </button>
          ) : null}
        </header>
        {proxDia ? (
          <div className="trilho">
            {d.proximos.map((p, i) => {
              const dia = new Date(p.scheduled_at);
              const novo = i === 0 || chaveDia(dia) !== chaveDia(new Date(d.proximos[i - 1].scheduled_at));
              return (
                <div key={p.publication_id}>
                  <small>{novo ? nomeDia(dia).split(",")[0] : ""}</small>
                  <PostTile item={p} onOpen={() => setAberto(p)} />
                </div>
              );
            })}
          </div>
        ) : (
          <div className="vazio">
            <p>Nada agendado.</p>
            <button type="button" className="btn primary" onClick={() => irPara("/aprovar")}>
              <CalendarPlus size={16} aria-hidden="true" /> Agendar vídeos
            </button>
          </div>
        )}
      </section>

      <div className="dash-periodo">
        <div className="seg" role="group" aria-label="Período dos gráficos">
          {[7, 30].map((n) => (
            <button key={n} type="button" className={`seg-btn${dias === n ? " active" : ""}`} aria-pressed={dias === n} onClick={() => setDias(n)}>
              {n} dias
            </button>
          ))}
        </div>
      </div>

      {temDados ? (
        <>
          <PorDia dados={d.por_dia} />
          <Calor posts={d.calor} views={d.views.calor} />
          <PorPerfil dados={d.por_conta} />
          {d.views.videos > 0 && (
            <>
              <TopVideo top={d.views.top} onOpen={setAberto} />
              <Views dados={d.views} />
            </>
          )}
          {d.motivos.length > 0 && <Motivos dados={d.motivos} />}
        </>
      ) : (
        <div className="vazio">
          <p>Nenhum post nos últimos {dias} dias. Os gráficos aparecem depois do primeiro.</p>
        </div>
      )}

      {aberto && <PostSheet item={aberto} onClose={() => setAberto(null)} onChange={carregar} />}
    </div>
  );
}
