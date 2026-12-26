import { useEffect, useMemo, useState } from "react";
import { CalendarClock, CalendarDays, Check, Ellipsis, FileDown, FileText, Package, Play, Plus, RefreshCw, X } from "lucide-react";
import { DropdownMenu, ErrorBanner, MenuItem, Modal, confirmar as confirmarDialogo } from "./Dialog";
import { Thumb, hora, nomeDia } from "./posts";
import {
  approveAllContent,
  approveContent,
  contentFileUrl,
  contentThumbUrl,
  editContent,
  importFromGenerator,
  isEligibleAccount,
  listAccounts,
  listContent,
  listImportable,
  redistributeContent,
  rejectAllContent,
  rejectContent,
  scheduleContent,
  videoDownloadUrl,
  videoThumbUrl,
  type ApprovalStatus,
  type ImportableVideo,
  type PubAccount,
  type PubContent,
} from "./api";

type LoteGroup = { key: string; job_id: number | null; videos: ImportableVideo[] };
type DayGroup = { dia: string; lotes: LoteGroup[] };

// Agrupa por dia (mais recente primeiro) e, dentro de cada dia, por lote (job_id) —
// mesma lógica do Histórico. Clicar num lote abre o modal de seleção de vídeos.
function groupByDayAndLote(items: ImportableVideo[]): DayGroup[] {
  const days: DayGroup[] = [];
  for (const v of items) {
    const dia = new Date(v.criado_em).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" });
    let day = days.find((d) => d.dia === dia);
    if (!day) {
      day = { dia, lotes: [] };
      days.push(day);
    }
    const key = v.job_id != null ? `lote-${v.job_id}` : `sem-lote-${dia}`;
    let lote = day.lotes.find((l) => l.key === key);
    if (!lote) {
      lote = { key, job_id: v.job_id, videos: [] };
      day.lotes.push(lote);
    }
    lote.videos.push(v);
  }
  for (const day of days) {
    day.lotes.sort((a, b) => (b.job_id ?? -1) - (a.job_id ?? -1));
  }
  return days;
}

function LoteImportModal({
  lote,
  accounts,
  onClose,
  onImported,
}: {
  lote: LoteGroup;
  accounts: PubAccount[];
  onClose: () => void;
  onImported: () => void;
}) {
  const [selected, setSelected] = useState<Set<number>>(new Set(lote.videos.map((v) => v.id)));
  // perfis destino — default: todas as contas aptas (mesmo comportamento de antes)
  const [profiles, setProfiles] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);

  useEffect(() => {
    setProfiles(new Set(accounts.filter(isEligibleAccount).map((a) => a.id)));
  }, [accounts]);

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  function toggleProfile(id: number) {
    setProfiles((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  async function confirmar() {
    if (selected.size === 0) return;
    if (accounts.length > 0 && profiles.size === 0) {
      setError("Selecione ao menos um perfil para receber os vídeos.");
      return;
    }
    setImporting(true);
    setError(null);
    try {
      await importFromGenerator([...selected], { account_ids: accounts.length ? [...profiles] : null });
      onImported();
      onClose();
    } catch (e) {
      setError(String(e));
      setImporting(false);
    }
  }

  return (
    <Modal title={lote.job_id != null ? `Lote ${lote.job_id}` : "Vídeos sem lote"} onClose={onClose} wide>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <div className="modal-actions" style={{ justifyContent: "space-between", marginTop: 0 }}>
        <span className="hint">
          {selected.size} de {lote.videos.length} selecionado(s)
        </span>
        <button
          className="btn sm"
          onClick={() =>
            setSelected(selected.size === lote.videos.length ? new Set() : new Set(lote.videos.map((v) => v.id)))
          }
        >
          {selected.size === lote.videos.length ? "Desmarcar todos" : "Selecionar todos"}
        </button>
      </div>
      <ul className="import-grid">
        {lote.videos.map((v) => (
          <li key={v.id} className={selected.has(v.id) ? "vcard selected" : "vcard"}>
            <label className="vsel">
              <input type="checkbox" checked={selected.has(v.id)} onChange={() => toggle(v.id)} />
            </label>
            <video src={videoDownloadUrl(v.id)} poster={videoThumbUrl(v.id)} controls playsInline preload="none" />
            <div className="vmeta">
              <div className="meta">{v.duracao ?? "?"}s</div>
              {v.legenda && (
                <div className="vlegenda">
                  <FileText size={12} /> {v.legenda}
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>
      <div className="field" style={{ marginTop: 14 }}>
        <span>
          Perfis que receberão os vídeos ({profiles.size} de {accounts.length})
        </span>
        {accounts.length === 0 ? (
          <div className="hint" style={{ fontWeight: 400 }}>
            Nenhuma conta cadastrada — os vídeos entram na fila de aprovação sem conta atribuída (cadastre em Contas).
          </div>
        ) : (
          <>
            <div className="checkrow" style={{ gap: 8, marginTop: 6 }}>
              <button type="button" className="linkbtn" onClick={() => setProfiles(new Set(accounts.map((a) => a.id)))}>
                Todos
              </button>
              <button
                type="button"
                className="linkbtn"
                onClick={() => setProfiles(new Set(accounts.filter(isEligibleAccount).map((a) => a.id)))}
              >
                Apenas aptas
              </button>
              <button type="button" className="linkbtn" onClick={() => setProfiles(new Set())}>
                Nenhum
              </button>
            </div>
            <div className="checklist" style={{ marginTop: 6 }}>
              {accounts.map((a) => (
                <label key={a.id} className={profiles.has(a.id) ? "chk picked" : "chk"}>
                  <input
                    type="checkbox"
                    checked={profiles.has(a.id)}
                    disabled={!a.ativa}
                    onChange={() => toggleProfile(a.id)}
                  />
                  <span className="chk-name">@{a.username}</span>
                  {!a.ativa ? (
                    <span className="hint" style={{ fontWeight: 400 }}>(desativada)</span>
                  ) : a.status !== "pronta" || a.automation_status === "pausada" ? (
                    <span className="hint" style={{ fontWeight: 400 }}>
                      ({a.status === "pronta" ? "automação pausada" : a.status})
                    </span>
                  ) : null}
                </label>
              ))}
            </div>
          </>
        )}
      </div>
      <div className="modal-actions">
        <button className="btn ghost" onClick={onClose}>
          Cancelar
        </button>
        <button className="btn primary" onClick={confirmar} disabled={selected.size === 0 || importing}>
          <FileDown size={14} /> {importing ? "Importando…" : `Importar ${selected.size}`}
        </button>
      </div>
    </Modal>
  );
}

function ImportPanel({ onImported, accounts }: { onImported: () => void; accounts: PubAccount[] }) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<ImportableVideo[]>([]);
  const [openLote, setOpenLote] = useState<LoteGroup | null>(null);
  const [error, setError] = useState<string | null>(null);

  function refresh() {
    listImportable().then(setItems).catch((e) => setError(String(e)));
  }

  useEffect(() => {
    if (open) refresh();
  }, [open]);

  const days = useMemo(() => groupByDayAndLote(items), [items]);

  // importou: fecha TODOS os modais sozinho (lote + histórico) e atualiza a fila
  function handleImported() {
    setOpenLote(null);
    setOpen(false);
    onImported();
  }

  return (
    <>
      <button type="button" className="btn primary enxuto" aria-label="Adicionar vídeos" onClick={() => setOpen(true)}>
        <Plus size={16} aria-hidden="true" /> Vídeos
      </button>

      {open && (
        <Modal title="Escolha um lote de vídeos" onClose={() => setOpen(false)} wide scroll>
          <ErrorBanner error={error} onClose={() => setError(null)} />
          {days.length === 0 ? (
            <div className="empty">Nenhum vídeo novo. Gere vídeos em Criar.</div>
          ) : (
            days.map((day) => (
              <div key={day.dia} className="day-group">
                <div className="day-header">
                  <CalendarDays size={14} /> {day.dia}
                </div>
                <ul className="list" style={{ marginTop: 8 }}>
                  {day.lotes.map((l) => (
                    <li key={l.key} className="card">
                      <div className="card-main">
                        <strong>
                          <Package size={14} /> {l.job_id != null ? `Lote ${l.job_id}` : "Sem lote"}
                        </strong>
                        <div className="meta">{l.videos.length} vídeo(s)</div>
                      </div>
                      <div className="card-actions">
                        <button className="btn primary sm" onClick={() => setOpenLote(l)}>
                          Escolher
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </Modal>
      )}

      {openLote && (
        <LoteImportModal lote={openLote} accounts={accounts} onClose={() => setOpenLote(null)} onImported={handleImported} />
      )}
    </>
  );
}

function toLocalInput(dt: string | null): string {
  // converte ISO (UTC) para o formato do <input type="datetime-local"> no fuso do navegador
  if (!dt) return "";
  const d = new Date(dt);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function ContentCard({
  content,
  accounts,
  onChange,
  selectable,
  selected,
  onToggleSelect,
}: {
  content: PubContent;
  accounts: PubAccount[];
  onChange: () => void;
  selectable?: boolean;
  selected?: boolean;
  onToggleSelect?: () => void;
}) {
  const [legenda, setLegenda] = useState(content.legenda ?? "");
  const [agendando, setAgendando] = useState(false);
  const [vendo, setVendo] = useState(false);
  const [quando, setQuando] = useState(toLocalInput(content.scheduled_at));
  const [salvandoAgendamento, setSalvandoAgendamento] = useState(false);
  const [erroAgendamento, setErroAgendamento] = useState<string | null>(null);
  const account = accounts.find((a) => a.id === content.account_id);

  async function salvarLegenda() {
    await editContent(content.id, { legenda });
    onChange();
  }

  async function mudarConta(id: number) {
    await editContent(content.id, { account_id: id });
    onChange();
  }

  async function salvarAgendamento() {
    if (!quando) return;
    setSalvandoAgendamento(true);
    setErroAgendamento(null);
    try {
      await scheduleContent(content.id, new Date(quando).toISOString());
      setAgendando(false);
      onChange();
    } catch (e) {
      setErroAgendamento(String(e));
    } finally {
      setSalvandoAgendamento(false);
    }
  }

  return (
    <li className={selected ? "aprovar sel" : "aprovar"}>
      <button type="button" className="aprovar-capa" onClick={() => setVendo(true)} aria-label="Ver vídeo">
        <Thumb src={contentThumbUrl(content.id)} />
        <Play size={22} fill="currentColor" aria-hidden="true" />
      </button>
      {selectable && (
        <label className="aprovar-sel">
          <input type="checkbox" checked={!!selected} onChange={onToggleSelect} aria-label="Selecionar" />
        </label>
      )}
      <div className="aprovar-corpo">
        {content.approval_status === "pendente" ? (
          <>
            <select aria-label="Perfil" value={content.account_id ?? ""} onChange={(e) => e.target.value && mudarConta(Number(e.target.value))}>
              <option value="">Escolha o perfil</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  @{a.username}
                </option>
              ))}
            </select>
            <textarea
              value={legenda}
              onChange={(e) => setLegenda(e.target.value)}
              onBlur={salvarLegenda}
              placeholder="Legenda (vazia usa a do perfil)"
              aria-label="Legenda"
              rows={3}
            />
            <div className="aprovar-acoes">
              <button type="button" className="btn primary" onClick={() => approveContent([content.id]).then(onChange)}>
                <Check size={16} aria-hidden="true" /> Aprovar
              </button>
              <DropdownMenu
                trigger={({ toggle }) => (
                  <button type="button" className="iconbtn" aria-label="Mais opções" onClick={toggle}>
                    <Ellipsis size={20} />
                  </button>
                )}
              >
                {(close) => (
                  <>
                    <MenuItem
                      onClick={() => {
                        close();
                        redistributeContent(content.id).then(onChange);
                      }}
                    >
                      <RefreshCw size={16} /> Sortear outro perfil
                    </MenuItem>
                    <MenuItem
                      danger
                      onClick={() => {
                        close();
                        rejectContent([content.id]).then(onChange);
                      }}
                    >
                      <X size={16} /> Rejeitar
                    </MenuItem>
                  </>
                )}
              </DropdownMenu>
            </div>
          </>
        ) : (
          <>
            <strong>{account ? `@${account.username}` : "Sem perfil"}</strong>
            <small>
              {content.scheduled_at
                ? `${nomeDia(new Date(content.scheduled_at))}, ${hora(content.scheduled_at)}`
                : content.approval_status === "aprovado"
                  ? "Aguardando horário"
                  : "Rejeitado"}
            </small>
            {content.legenda && <p>{content.legenda}</p>}
            {content.approval_status === "aprovado" && !agendando && (
              <button type="button" className="btn" onClick={() => setAgendando(true)}>
                <CalendarClock size={16} aria-hidden="true" /> Escolher horário
              </button>
            )}
            {agendando && (
              <>
                <input type="datetime-local" aria-label="Horário" value={quando} onChange={(e) => setQuando(e.target.value)} />
                <button type="button" className="btn primary" disabled={!quando || salvandoAgendamento} onClick={salvarAgendamento}>
                  {salvandoAgendamento ? "Salvando…" : "Salvar horário"}
                </button>
                <ErrorBanner error={erroAgendamento} onClose={() => setErroAgendamento(null)} />
              </>
            )}
          </>
        )}
      </div>
      {vendo && (
        <Modal title={account ? `@${account.username}` : "Vídeo"} onClose={() => setVendo(false)} scroll>
          <div className="sheet-media">
            {/\.(jpe?g|png|webp)$/i.test(content.caminho) ? (
              <Thumb src={contentFileUrl(content.id)} />
            ) : (
              <video src={contentFileUrl(content.id)} poster={contentThumbUrl(content.id)} controls playsInline preload="none" />
            )}
          </div>
        </Modal>
      )}
    </li>
  );
}

export default function Approval() {
  const [status, setStatus] = useState<ApprovalStatus>("pendente");
  const [items, setItems] = useState<PubContent[]>([]);
  const [accounts, setAccounts] = useState<PubAccount[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);

  function refresh() {
    window.dispatchEvent(new Event("nitro-pendentes")); // atualiza a bolinha da aba
    listContent(status).then(setItems).catch((e) => setError(String(e)));
    listAccounts().then(setAccounts).catch(() => {});
  }

  useEffect(refresh, [status]);


  const nada = { pendente: "Nenhum vídeo esperando aprovação.", aprovado: "Nenhum vídeo aprovado.", rejeitado: "Nenhum vídeo rejeitado." };

  return (
    <>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <div className="barra">
        <div className="seg" role="group" aria-label="Mostrar">
          {(["pendente", "aprovado", "rejeitado"] as const).map((st) => (
            <button
              key={st}
              type="button"
              className={`seg-btn${status === st ? " active" : ""}`}
              aria-pressed={status === st}
              onClick={() => {
                setStatus(st);
                setSelected(new Set());
              }}
            >
              {{ pendente: "Pendentes", aprovado: "Aprovados", rejeitado: "Rejeitados" }[st]}
            </button>
          ))}
        </div>
        <ImportPanel onImported={refresh} accounts={accounts} />
      </div>

      {items.length === 0 && <div className="vazio">{nada[status]}</div>}

      {status === "pendente" && items.length > 1 && (
        <div className="duas">
          <button type="button" className="btn primary" onClick={() => approveAllContent().then(refresh)}>
            <Check size={16} aria-hidden="true" /> Aprovar todos ({items.length})
          </button>
          <button
            type="button"
            className="btn danger"
            onClick={async () => {
              if (
                await confirmarDialogo({
                  title: `Rejeitar os ${items.length} vídeos?`,
                  message: "Eles saem da lista e não serão postados.",
                  confirmLabel: "Rejeitar todos",
                })
              )
                rejectAllContent().then(refresh);
            }}
          >
            <X size={16} aria-hidden="true" /> Rejeitar todos
          </button>
        </div>
      )}

      <ul className="aprovar-lista">
        {items.map((c) => (
          <ContentCard
            key={c.id}
            content={c}
            accounts={accounts}
            onChange={refresh}
            selectable={status === "pendente"}
            selected={selected.has(c.id)}
            onToggleSelect={() =>
              setSelected((prev) => {
                const next = new Set(prev);
                next.has(c.id) ? next.delete(c.id) : next.add(c.id);
                return next;
              })
            }
          />
        ))}
      </ul>

      {selected.size > 0 && (
        <div className="lote">
          <span>{selected.size}</span>
          <button
            type="button"
            className="btn primary"
            onClick={() =>
              approveContent([...selected]).then(() => {
                setSelected(new Set());
                refresh();
              })
            }
          >
            <Check size={16} aria-hidden="true" /> Aprovar
          </button>
        </div>
      )}
    </>
  );
}
