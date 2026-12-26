import { useEffect, useState } from "react";
import { CircleUserRound, House, Images, LogOut, Moon, Plus, Send, Shield, Sun, UsersRound, type LucideIcon } from "lucide-react";
import { clearToken, getToken, listContent, me, type UserOut } from "./api";
import Plans from "./Plans";
import Admin from "./Admin";
import Landing from "./Landing";
import Legal from "./Legal";
import Auth from "./Auth";
import Dashboard from "./Dashboard";
import MediaLibrary from "./MediaLibrary";
import Phrases from "./Phrases";
import Create from "./Create";
import History from "./History";
import ApiKeys from "./ApiKeys";
import Utils from "./Utils";
import Publishing from "./Publishing";
import Approval from "./Approval";
import Stories from "./Stories";
import Calendar from "./Calendar";
import Accounts from "./Accounts";
import Notifications from "./Notifications";
import { pararPush, sincronizarPush } from "./push";
import { irPara } from "./nav";
import { ConfirmDialog, ConfirmHost } from "./Dialog";

type Section =
  | "inicio"
  | "publicacao"
  | "calendario"
  | "stories"
  | "aprovacao"
  | "criar"
  | "midias"
  | "frases"
  | "historico"
  | "contas"
  | "notificacoes"
  | "utilitarios"
  | "api"
  | "planos"
  | "admin";

/** O menu tem poucas ÁREAS; o que é parecido fica junto, em abas dentro da área. */
type Area = { id: string; nome: string; curto?: string; icon: LucideIcon; abas: { id: Section; nome: string }[] };
const AREAS: Area[] = [
  { id: "inicio", nome: "Início", icon: House, abas: [{ id: "inicio", nome: "Início" }] },
  {
    id: "publicar",
    nome: "Publicação",
    curto: "Publicar",
    icon: Send,
    abas: [
      { id: "publicacao", nome: "Fila" },
      { id: "calendario", nome: "Calendário" },
      { id: "stories", nome: "Stories" },
      { id: "aprovacao", nome: "Aprovar" },
    ],
  },
  { id: "criar", nome: "Criar vídeos", curto: "Criar", icon: Plus, abas: [{ id: "criar", nome: "Criar vídeos" }] },
  {
    id: "biblioteca",
    nome: "Biblioteca",
    icon: Images,
    abas: [
      { id: "midias", nome: "Mídias" },
      { id: "frases", nome: "Frases" },
      { id: "historico", nome: "Vídeos" },
    ],
  },
  { id: "perfis", nome: "Perfis", icon: UsersRound, abas: [{ id: "contas", nome: "Perfis" }] },
  {
    id: "conta",
    nome: "Minha conta",
    icon: CircleUserRound,
    abas: [
      { id: "notificacoes", nome: "Notificações" },
      { id: "utilitarios", nome: "Utilitários" },
      { id: "api", nome: "Chaves de API" },
      { id: "planos", nome: "Plano" },
    ],
  },
  { id: "admin", nome: "Admin", icon: Shield, abas: [{ id: "admin", nome: "Admin" }] },
];
// "Minha conta" e "Admin" não ocupam a barra do celular: ficam no botão do topo
const NA_BARRA = ["inicio", "publicar", "criar", "biblioteca", "perfis"];

const PATHS: Record<Section, string> = {
  inicio: "/inicio",
  publicacao: "/publicacao",
  calendario: "/calendario",
  stories: "/stories",
  aprovacao: "/aprovar",
  criar: "/criar",
  midias: "/midias",
  frases: "/frases",
  historico: "/historico",
  contas: "/contas",
  notificacoes: "/notificacoes",
  utilitarios: "/utilitarios",
  api: "/api",
  planos: "/planos",
  admin: "/admin",
};

type Theme = "dark" | "light";

// rotas públicas (sem login). Logado em "/entrar" ou "/" cai no app normalmente.
const PUBLICAS = new Set(["/termos", "/privacidade"]);

function sectionFromPath(path: string): Section {
  return (Object.keys(PATHS) as Section[]).find((s) => PATHS[s] === path) ?? "inicio";
}

/** Quantos vídeos esperam aprovação (bolinha na aba Aprovar). */
function usePendentes(ligado: boolean, section: Section) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!ligado) return;
    const load = () => listContent("pendente").then((c) => setN(c.length)).catch(() => {});
    load();
    const id = setInterval(load, 30000);
    window.addEventListener("nitro-pendentes", load);
    return () => {
      clearInterval(id);
      window.removeEventListener("nitro-pendentes", load);
    };
  }, [ligado, section]);
  return n;
}

export default function App() {
  const [logged, setLogged] = useState<boolean>(!!getToken());
  const [section, setSection] = useState<Section>(() => sectionFromPath(window.location.pathname));
  const [confirmaSair, setConfirmaSair] = useState(false);
  const [user, setUser] = useState<UserOut | null>(null);
  // caminho atual — decide as páginas públicas (início, entrar, termos...)
  const [path, setPath] = useState(window.location.pathname);
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem("nitro-theme") as Theme) || "dark");

  // sem assinatura ativa: só a tela de planos fica disponível
  const visivel = (id: Section) => (!user?.tem_acesso ? id === "planos" : id !== "admin" || user.is_admin);
  const areas = AREAS.map((a) => ({ ...a, abas: a.abas.filter((t) => visivel(t.id)) })).filter((a) => a.abas.length > 0);
  const atual: Section = visivel(section) ? section : "planos";
  const area = AREAS.find((a) => a.abas.some((t) => t.id === atual))!;
  const abas = areas.find((a) => a.id === area.id)?.abas ?? [];
  const pendentes = usePendentes(logged && !!user?.tem_acesso && area.id === "publicar", atual);

  // mantém a tela em sincronia com a URL (irPara, voltar/avançar)
  useEffect(() => {
    const onPop = () => {
      setSection(sectionFromPath(window.location.pathname));
      setPath(window.location.pathname);
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  // normaliza a URL inicial (ex.: "/" vira "/inicio") sem empilhar no histórico.
  // Só para quem está logado: visitante fica nas páginas públicas.
  useEffect(() => {
    if (logged && !PUBLICAS.has(window.location.pathname) && window.location.pathname !== PATHS[section]) {
      window.history.replaceState(null, "", PATHS[section]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Aplica o tema na tag <html>, na barra do sistema, e guarda a escolha.
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#000000" : "#ffffff");
    localStorage.setItem("nitro-theme", theme);
  }, [theme]);

  // se qualquer chamada retornar 401, o api.ts dispara este evento
  useEffect(() => {
    const onUnauth = () => setLogged(false);
    window.addEventListener("nitro-unauth", onUnauth);
    return () => window.removeEventListener("nitro-unauth", onUnauth);
  }, []);

  // perfil + plano: recarrega ao logar e sempre que a API responder 402
  // (assinatura caiu ou limite do plano atingido)
  useEffect(() => {
    if (!logged) {
      setUser(null);
      return;
    }
    const load = () => me().then(setUser).catch(() => {});
    load();
    window.addEventListener("nitro-paywall", load);
    return () => window.removeEventListener("nitro-paywall", load);
  }, [logged]);

  // aparelho com notificações ativadas: passa a receber as do usuário logado
  useEffect(() => {
    if (logged) sincronizarPush().catch(() => {});
  }, [logged]);

  // páginas legais: abertas para todos, logado ou não
  if (path === "/termos" || path === "/privacidade") return <Legal pagina={path === "/termos" ? "termos" : "privacidade"} />;

  if (!logged) {
    if (path === "/entrar" || path === "/cadastro")
      return (
        <Auth
          key={path}
          inicial={path === "/cadastro" ? "registro" : "login"}
          onAuth={() => {
            window.history.replaceState(null, "", PATHS.inicio);
            setPath(PATHS.inicio);
            setSection("inicio");
            setLogged(true);
          }}
        />
      );
    return <Landing />;
  }
  if (!user) return <div className="loading">Carregando…</div>;

  async function logout() {
    // antes de apagar o token; sem internet não pode travar a saída
    await Promise.race([pararPush().catch(() => {}), new Promise((ok) => setTimeout(ok, 3000))]);
    clearToken();
    setLogged(false);
    setUser(null);
    window.history.pushState(null, "", "/");
    setPath("/");
  }

  return (
    <div className="app">
      <a className="skip-link" href="#conteudo">
        Pular para o conteúdo
      </a>
      <header className="topbar">
        <h1>{atual === "inicio" ? <span className="logo">Nitro</span> : area.nome}</h1>
        <button
          type="button"
          className={`iconbtn topbar-conta${area.id === "conta" ? " on" : ""}`}
          aria-label="Minha conta"
          onClick={() => irPara(PATHS[areas.find((a) => a.id === "conta")!.abas[0].id])}
        >
          <CircleUserRound size={26} strokeWidth={1.75} />
        </button>
      </header>

      <nav className="menu" aria-label="Menu principal">
        <span className="logo">Nitro</span>
        {areas.map((a) => {
          const Icone = a.icon;
          const on = a.id === area.id;
          return (
            <button
              key={a.id}
              type="button"
              className={`${on ? "on" : ""}${NA_BARRA.includes(a.id) ? "" : " so-desktop"}${a.id === "criar" ? " criar" : ""}`}
              aria-current={on ? "page" : undefined}
              onClick={() => irPara(PATHS[a.abas[0].id])}
            >
              <span>
                <Icone size={24} strokeWidth={on ? 2.25 : 1.75} aria-hidden="true" />
              </span>
              <small>{a.curto ?? a.nome}</small>
            </button>
          );
        })}
      </nav>

      <main id="conteudo" tabIndex={-1}>
        {abas.length > 1 && (
          <nav className="abas" aria-label={area.nome}>
            {abas.map((t) => (
              <button
                key={t.id}
                type="button"
                className={t.id === atual ? "on" : ""}
                aria-current={t.id === atual ? "page" : undefined}
                onClick={() => irPara(PATHS[t.id])}
              >
                {t.nome}
                {t.id === "aprovacao" && pendentes > 0 && <b>{pendentes}</b>}
              </button>
            ))}
          </nav>
        )}
        {atual === "inicio" && <Dashboard />}
        {atual === "publicacao" && <Publishing />}
        {atual === "calendario" && <Calendar />}
        {atual === "stories" && <Stories />}
        {atual === "aprovacao" && <Approval />}
        {atual === "criar" && <Create />}
        {atual === "midias" && <MediaLibrary />}
        {atual === "frases" && <Phrases />}
        {atual === "historico" && <History />}
        {atual === "contas" && <Accounts />}
        {atual === "notificacoes" && <Notifications />}
        {atual === "utilitarios" && <Utils />}
        {atual === "api" && <ApiKeys />}
        {atual === "planos" && <Plans />}
        {atual === "admin" && user.is_admin && <Admin />}

        {area.id === "conta" && (
          <ul className="linhas rodape-conta">
            <li>
              <button type="button" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
                {theme === "dark" ? <Sun size={20} aria-hidden="true" /> : <Moon size={20} aria-hidden="true" />}
                <span>{theme === "dark" ? "Usar tema claro" : "Usar tema escuro"}</span>
              </button>
            </li>
            {user.is_admin && (
              <li className="so-celular">
                <button type="button" onClick={() => irPara(PATHS.admin)}>
                  <Shield size={20} aria-hidden="true" />
                  <span>Administração</span>
                </button>
              </li>
            )}
            <li>
              <button type="button" className="st-danger" onClick={() => setConfirmaSair(true)}>
                <LogOut size={20} aria-hidden="true" />
                <span>Sair</span>
                <small className="corta">{user.email}</small>
              </button>
            </li>
          </ul>
        )}
      </main>

      <ConfirmHost />
      {confirmaSair && (
        <ConfirmDialog
          title="Sair da conta?"
          message="Você vai precisar digitar o e-mail e a senha de novo para entrar."
          confirmLabel="Sair"
          cancelLabel="Ficar"
          tone="primary"
          onConfirm={() => {
            setConfirmaSair(false);
            logout();
          }}
          onClose={() => setConfirmaSair(false)}
        />
      )}
    </div>
  );
}
