import { useEffect, useState } from "react";
import { ErrorBanner } from "./Dialog";
import { getNotifications, saveNotificationPrefs, testPush, type NotificationPrefs } from "./api";
import { ativarPush, desativarPush, endpointAtual, pushAtivo, suportePush, type PushSuporte } from "./push";

const TIPOS: { id: keyof NotificationPrefs; titulo: string; desc: string }[] = [
  { id: "reel_publicado", titulo: "Reel postado", desc: "Quando um reel for postado no Instagram." },
  { id: "story_publicado", titulo: "Story postado", desc: "Quando um story for postado no Instagram." },
  { id: "reel_falhou", titulo: "Reel não postado", desc: "Quando um reel falhar em todas as tentativas." },
  { id: "story_falhou", titulo: "Story não postado", desc: "Quando um story falhar em todas as tentativas." },
  {
    id: "perfil_desconectado",
    titulo: "Perfil desconectado",
    desc: "Quando um perfil sair do Instagram ou o proxy dele parar de responder.",
  },
];

const SEM_SUPORTE: Record<Exclude<PushSuporte, "ok">, string> = {
  "iphone-instalar":
    "No iPhone, abra o Nitro no Safari, toque em Compartilhar e em “Adicionar à Tela de Início”. Depois abra pelo ícone e volte aqui. Se o ícone já existe, apague e adicione de novo. Precisa do iOS 16.4 ou mais novo.",
  "sem-https": "As notificações só funcionam no endereço seguro do Nitro (que começa com https://).",
  "sem-suporte": "Este navegador não recebe notificações. Tente pelo Chrome, Edge, Firefox ou Safari atualizado.",
};

const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

export default function Notifications() {
  const suporte = suportePush();
  const [prefs, setPrefs] = useState<NotificationPrefs | null>(null);
  const [ativo, setAtivo] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getNotifications().then((n) => setPrefs(n.prefs)).catch((e) => setError(msg(e)));
    pushAtivo().then(setAtivo).catch(() => {});
  }, []);

  async function executar(acao: () => Promise<void>) {
    setOcupado(true);
    setError(null);
    setAviso(null);
    try {
      await acao();
    } catch (e) {
      setError(msg(e));
    } finally {
      setAtivo(await pushAtivo().catch(() => false));
      setOcupado(false);
    }
  }

  async function testar() {
    const endpoint = await endpointAtual();
    if (!endpoint) throw new Error("Ative as notificações neste aparelho primeiro.");
    await testPush(endpoint);
    setAviso("Teste enviado. Ele deve aparecer em alguns segundos.");
  }

  async function mudar(id: keyof NotificationPrefs, valor: boolean) {
    if (!prefs) return;
    const antes = prefs;
    const novo = { ...prefs, [id]: valor };
    setPrefs(novo);
    setOcupado(true);
    setError(null);
    try {
      await saveNotificationPrefs(novo);
    } catch (e) {
      setPrefs(antes);
      setError(msg(e));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {aviso && (
        <div className="notice-ok" role="status">
          <span>{aviso}</span>
        </div>
      )}

      <div className="card notif-card">
        <div className="card-main">
          <strong>Neste aparelho</strong>
          <div className="meta">
            {suporte !== "ok"
              ? SEM_SUPORTE[suporte]
              : ativo
                ? "Ativadas. Você recebe os avisos mesmo com o Nitro fechado."
                : "Desativadas. Ative em cada aparelho onde quiser receber."}
          </div>
        </div>
        {suporte === "ok" && (
          <div className="card-actions">
            {ativo ? (
              <>
                <button className="btn" disabled={ocupado} onClick={() => executar(testar)}>
                  Enviar teste
                </button>
                <button className="btn danger" disabled={ocupado} onClick={() => executar(desativarPush)}>
                  Desativar
                </button>
              </>
            ) : (
              <button className="btn primary" disabled={ocupado} onClick={() => executar(ativarPush)}>
                {ocupado ? "Ativando…" : "Ativar notificações"}
              </button>
            )}
          </div>
        )}
      </div>

      {prefs && (
        <fieldset className="notif-tipos">
          <legend>O que você quer receber</legend>
          <p className="hint">Vale para todos os seus aparelhos.</p>
          {TIPOS.map((t) => (
            <label key={t.id} className="switch-row">
              <input
                type="checkbox"
                checked={prefs[t.id]}
                disabled={ocupado}
                onChange={(e) => mudar(t.id, e.target.checked)}
              />
              <span>
                {t.titulo}
                <span className="meta">{t.desc}</span>
              </span>
            </label>
          ))}
        </fieldset>
      )}
    </>
  );
}
