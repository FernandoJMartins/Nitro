import { getNotifications, subscribePush, unsubscribePush } from "./api";

// "1" = a pessoa ativou as notificações NESTE aparelho (sobrevive ao sair/entrar)
const ATIVO_KEY = "nitro-push";

export type PushSuporte = "ok" | "iphone-instalar" | "sem-https" | "sem-suporte";

export function suportePush(): PushSuporte {
  if (!window.isSecureContext) return "sem-https";
  if ("serviceWorker" in navigator && "PushManager" in window && "Notification" in window) return "ok";
  // o iPhone/iPad só libera notificação para o app aberto pela Tela de Início
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  return ios ? "iphone-instalar" : "sem-suporte";
}

export async function registrarServiceWorker() {
  if (!("serviceWorker" in navigator)) return;
  await navigator.serviceWorker.register("/sw.js");
}

async function inscricaoAtual(): Promise<PushSubscription | null> {
  const reg = await navigator.serviceWorker.getRegistration();
  return (await reg?.pushManager.getSubscription()) ?? null;
}

function b64u(buf: ArrayBuffer | null): string {
  return btoa(String.fromCharCode(...new Uint8Array(buf ?? new ArrayBuffer(0))))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}
function deB64u(s: string): Uint8Array<ArrayBuffer> {
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function inscrever() {
  await registrarServiceWorker();
  const reg = await navigator.serviceWorker.ready;
  const { chave_publica } = await getNotifications();
  let sub = await reg.pushManager.getSubscription();
  // o servidor trocou de chave: a inscrição antiga não funciona mais
  if (sub && b64u(sub.options.applicationServerKey) !== chave_publica) {
    await sub.unsubscribe();
    sub = null;
  }
  sub ??= await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: deB64u(chave_publica) });
  await subscribePush({ endpoint: sub.endpoint, p256dh: b64u(sub.getKey("p256dh")), auth: b64u(sub.getKey("auth")) });
}

export async function pushAtivo(): Promise<boolean> {
  return (
    suportePush() === "ok" &&
    Notification.permission === "granted" &&
    localStorage.getItem(ATIVO_KEY) === "1" &&
    (await inscricaoAtual()) !== null
  );
}

/** Precisa ser chamado direto do toque num botão (exigência do iPhone). */
export async function ativarPush() {
  const permissao = await Notification.requestPermission();
  if (permissao !== "granted")
    throw new Error("O aparelho não permitiu as notificações. Libere o Nitro nos Ajustes do aparelho e tente de novo.");
  await inscrever();
  localStorage.setItem(ATIVO_KEY, "1");
}

export async function desativarPush() {
  localStorage.removeItem(ATIVO_KEY);
  await pararPush();
}

/** Ao entrar/abrir o app: liga este aparelho ao usuário logado e renova a inscrição. */
export async function sincronizarPush() {
  if (suportePush() !== "ok") return;
  if (Notification.permission === "granted" && localStorage.getItem(ATIVO_KEY) === "1") await inscrever();
}

/** Este aparelho deixa de receber (também usado ao sair da conta). */
export async function pararPush() {
  if (suportePush() !== "ok") return;
  const sub = await inscricaoAtual();
  if (!sub) return;
  // cancelar no aparelho já basta: o servidor descarta a inscrição no próximo envio
  await Promise.allSettled([unsubscribePush(sub.endpoint), sub.unsubscribe()]);
}

export async function endpointAtual(): Promise<string | null> {
  return (await inscricaoAtual())?.endpoint ?? null;
}
