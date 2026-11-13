# Proposta — Fábrica de Contas (módulo novo dentro do Nitro)

- **Status:** proposta (nada implementado ainda)
- **Branch:** `fabrica-contas` — nunca tocar `main` sem ordem explícita do operador
- **Data:** 2026-11-13

## 1. Decisão de arquitetura

A fábrica de contas será um **módulo novo dentro do Nitro** (`backend/app/account_factory/`),
não um aplicativo separado. Razões:

- **A sessão deixa de ser um problema de integração.** A conta criada é gravada direto
  em `pub_accounts` com `session_data` preenchido — o scheduler de publicação já lê dali.
  Não existe etapa de "importar sessão" nem segundo login.
- **Reuso total:** proxies + checagem + classificação de IP, fingerprint de device,
  criptografia em repouso, fork instagrapi fixado, scheduler/filas, notifier Telegram,
  painel Admin e auth (JWT/API key) já existem.
- **Um painel só:** a fábrica vira páginas novas no React existente.
- **Independência preservada:** Nitro e sms-receiver continuam rodando separados; a
  fábrica só **consome** a API do sms-receiver por HTTP (rede Tailscale).

Microsserviços foram descartados: um operador, volume baixo, APIs HTTP já prontas —
não há justificativa técnica (seção 6 do pedido original).

## 2. O que já existe e será reusado (sem mexer)

| Recurso existente | Onde | Uso na fábrica |
|---|---|---|
| Conta + sessão (`session_data`, estados, `senha_enc`) | `publishing/models.py` | Destino final de cada conta criada — nenhuma tabela nova para sessão |
| Proxy + checagem + tipo de IP (residencial/móvel/datacenter) | `publishing/core/proxies.py`, `services/ip_tipo.py` | Atribuição e validação do proxy antes de comprar número |
| Fingerprint de device por conta | `publishing/core/fingerprint.py` | Device próprio de cada conta na criação (anti-cruzamento) |
| Criptografia em repouso (Fernet) | `security.py` | Senha, número SMS e blobs sensíveis da fábrica |
| Fork instagrapi fixado (subzeroid) | `requirements.txt` | Login pós-criação e edição de perfil (`account_edit`, `account_change_picture`) |
| Scheduler com fila por conta (threads, sem Celery) | `publishing/core/workers.py` | Mesmo padrão para o worker da fábrica |
| Trava de 30 min após 429 | `login_bloqueado_ate` + `login_cooldown_min` | Quarentena **por proxy** após 429 na criação |
| Teste diário de login (canário) | `services/login_canary.py` | Semáforo: lote só compra SMS se o login está `ok` |
| Monitor de versão do fork | `services/lib_monitor.py`, `deploy/instagrapi_atualizacao.sh` | Fábrica respeita versão "pronta para usar" |
| Avisos Telegram | `services/notifier.py` | Alertas de lote, erro de proxy, intervenção humana |
| Validação de @ | formulário de contas (`frontend/src/Accounts.tsx`) | Mesmas regras nos 3 modos de username |
| Painel Admin → Sistema | `frontend/src/AdminSystem.tsx` | Novo bloco: heartbeat da fábrica, fila, lotes ativos |
| Limites de plano (SaaS) | `billing/limits.py` | Relevante só quando a fábrica for ao SaaS; no caseiro é neutro |

## 3. O que precisa ser construído (não existe em lugar nenhum)

1. **Motor de signup** — o fork instagrapi **não cria contas** (só loga/publica). A
   criação precisa de automação de navegador (ou emulação do fluxo do app). É o maior
   risco do projeto → **spike primeiro** (seção 13).
2. **Edição de perfil pós-criação** — foto, bio e nome via `account_edit` /
   `account_change_picture` do fork. O adapter atual do Nitro não cobre isso; fica no
   módulo novo (usa o mesmo fork, então o formato de sessão é idêntico).
3. **Máquina de estados + fila durável** da fábrica (tabelas próprias, seção 4).
4. **Painel da fábrica** — configuração do lote, acompanhamento, intervenção humana.

## 4. Desenho do módulo

```
backend/app/account_factory/
  __init__.py
  models.py      # FactoryBatch, FactoryAccount, FactoryConfig (tabelas novas)
  states.py      # estados e transições permitidas
  worker.py      # loop em thread (padrão workers.py), esperas via resume_at
  signup.py      # motor de criação (navegador) — fronteira isolada
  profile.py     # foto/bio/nome pós-espera
  sms.py         # cliente HTTP do sms-receiver (buy/check/finish/cancel/ban)
  proxies.py     # ocupação do pool (quantas contas por proxy) + quarentena
  router.py      # /api/v1/factory/* (painel)
  schemas.py

backend/app/routers/factory.py   # registrado em main.py ao lado dos demais
frontend/src/Factory.tsx         # página do painel
```

**Tabelas novas (não mexe nas existentes):**

- `factory_batches` — lote: quantidade, config congelada (nomes, usernames, fotos,
  bios, proxy por conta, `contas_por_proxy`), status, `resume_at`, contadores.
- `factory_accounts` — 1 linha por conta do lote: estado, `pub_account_id` (FK quando
  criada), número SMS/`pid` do pedido, tentativas, erros, `resume_at`.
- `factory_proxy_limits` — por proxy: `max_contas` (1–5, padrão do lote), `em_quarentena_ate`.
- `factory_config` — padrões do operador (fotos de perfil, bios, `contas_por_proxy`
  padrão, pacing, provedor/país/operadora favoritos do SMS).

**Endpoints (todos com auth do Nitro):**

- `GET/PUT /factory/config` — padrões (listas de fotos e bios, proxy padrão, pacing)
- `GET /factory/sms/opcoes` — opções de compra do SMS: **somente os favoritos** do
  sms-receiver (`GET /api/vn/favs`), cruzados com preço/taxa/estoque
  (`GET /api/vn/prices?product=instagram`) e saldo (`GET /api/vn/providers`)
- `POST /factory/batches` — cria lote (quantidade, nomes, modo de username, fotos,
  bios, escolha de provedor/país/operadora do SMS — padrão do lote ou por conta)
- `GET /factory/batches` · `GET /factory/batches/{id}` — acompanhamento (progresso)
- `POST /factory/batches/{id}/pause|resume|cancel` — controle do lote
- `POST /factory/accounts/{id}/continue` — intervenção humana (captcha/e-mail resolvido)
- `GET /factory/status` — heartbeat + pendências para o Admin → Sistema e painel:
  contas da fábrica **sem posts programados** e **sem stories programados**
  (junta `factory_accounts` × `pub_account_id` × `publications` pendentes)

**Painel (`Factory.tsx`):** barra de progresso do lote (contas concluídas/total) +
stepper de etapas por conta (fila de estados visível, polling de
`GET /factory/batches/{id}`) + a tela de escolha do SMS (favoritos com preço,
taxa e saldo, escolha manual). **Badge de pendências:** indicador no topo com
quantas contas da fábrica estão sem posts e/ou sem stories programados — só as
contas CRIADAS pela fábrica; contas logadas manualmente ficam fora dessa conta.

## 5. Máquina de estados

**Por conta** (cada transição é persistida antes de executar; idempotente):

```
configurada
  → atribuindo_proxy          (escolhe proxy com vaga, valida check + tipo de IP)
  → comprando_sms             (buy no sms-receiver; guarda pid)
  → criando                   (signup com o número; polling do código)
  → criada                    (finish no SMS; salva senha + session_data em pub_accounts)
  → aguardando_perfil (1h)    (resume_at; nunca sleep de processo)
  → configurando_perfil       (foto sorteada, bio sorteada, nome definido)
  → aguardando_publicacao (1h)
  → ativa                     (conta `pronta` no Nitro — publicações seguem pelo Nitro)

transversais:
  aguardando_humano           (captcha, verificação de e-mail, desafio)
  erro_<etapa>                (retry com backoff limitado por etapa)
  cancelada                   (lote cancelado ou tentativas esgotadas)
```

**Regra da fábrica (só contas CRIADAS por ela):** na ativação, a fábrica garante
conteúdo programado — reels pelo agendamento normal do Nitro e o **PRIMEIRO story
para sair logo após a 1h de espera** (nada de esperar o ciclo do dia seguinte):
cria o plano de story com horário já passado e o `_scheduled_for` existente agenda
"daqui a 2 minutos" — a publicação segue pelo fluxo normal. As mídias do primeiro
story vêm da config do lote (lista de imagens de story), e a fábrica cria a
`StoryConfig` da conta apontando para elas. Contas logadas
manualmente continuam no ciclo diário como hoje, sem obrigação de story após 1h.

**Por lote:** `preparando → em_andamento → pausado → concluído | falhou | cancelado`.
Pausar lote impede novas transições; contas em andamento terminam a etapa atual.

**Idempotência:** chave natural `pid` do pedido SMS (nunca compra 2x o mesmo número) e
unicidade `user_id+platform+username` de `pub_accounts` (nunca registra 2x a mesma conta).
Retries re-executam a **mesma** transição, nunca criam uma nova.

## 6. Fluxo de SMS (sms-receiver, sem mudanças nele)

- **Escolha manual, nunca automática.** O painel mostra **somente os favoritos**
  salvos no sms-receiver (`GET /api/vn/favs`), cruzados com preço/taxa/estoque
  (`GET /api/vn/prices?product=instagram`) e com o saldo de cada provedor
  (`GET /api/vn/providers`). O operador compara custo e taxa de sucesso e escolhe
  provedor/país/operadora. **País é livre** — nada fixado em Brasil.
- A escolha vale como padrão do lote e pode ser ajustada **por conta** (ex.: lote
  de 3 contas, cada uma com sua combinação provedor/país/operadora).
- Taxa de sucesso (`rate`): hoje só o 5sim informa; nos demais provedores aparece
  "n/d" no painel (e no spike).
- Por conta: `POST /api/vn/buy` com a combinação escolhida.
- Código: o sms-receiver já faz polling dos pedidos ativos a cada 5s; a fábrica
  consulta `GET /api/vn/orders` e lê o código do pedido (`status RECEIVED`).
- Fim: `POST /api/vn/orders/{pid}/finish` no sucesso; `cancel` em falha recuperável;
  `ban` quando o número/operadora se mostra inutilizável.
- Rede: ambos na Tailscale, como hoje. Adição opcional de `API_TOKEN` nas rotas
  `/api/vn/*` fica **para depois** (decisão pendente, não bloqueia).

## 7. Proxies centralizados

- O pool continua sendo `pub_proxies` (fonte de execução no Nitro). A fábrica adiciona
  **ocupação** em `factory_proxy_limits`: `max_contas` configurável por proxy (1–5;
  padrão do lote), e contagem = contas `pub_accounts` com aquele `proxy_id`.
- Antes de comprar número: proxy precisa estar `verde` e com IP **residencial/móvel**
  (classificação existente em `ip_tipo.py`); datacenter trava a etapa com aviso.
- 429 na criação → **quarentena do proxy** (`em_quarentena_ate`, padrão 30 min, mesmo
  espírito de `login_bloqueado_ate`). A conta pula para outro proxy do lote.
- `proxy_id` de conta ativa nunca muda sozinho — só rotação explícita no painel, com log.

## 8. Vigilância integrada (o que chegou no Nitro entra na fábrica)

- **Canário diário** → semáforo do lote: se `bloqueado`, pausa antes de gastar saldo SMS.
- **Versão do fork** → fábrica só roda criação com versão "pronta para usar"; estado
  visível no Admin → Sistema.
- **Trava 429** → quarentena por proxy na criação (seção 7).
- **Aviso de proxy ruim** → pré-requisito de compra (seção 7).
- **Sessão em primeiro lugar** → a fábrica guarda a sessão criada como blob completo
  (filosofia do "cookie de sessão como padrão"), não como senha solta.
- **Validação de @** → reusada nos 3 modos de username (manual / prompt / sugestão do Instagram).
- **Admin → Sistema** → bloco novo com heartbeat, fila por estado, lotes ativos, erros.

## 9. E-mail (opcional desde o dia 1)

Fluxo de criação **só com SMS**, como o operador definiu. Aviso honesto: o Instagram
às vezes pede o e-mail mesmo assim (etapa de confirmação/checkpoint) — nesse caso a
conta vai para `aguardando_humano` e o operador informa um e-mail no painel. Por isso
`email` nasce como campo **opcional** na config da conta (sem caixa própria, sem
obrigatoriedade) — se o fluxo exigir, é preencher o campo, não refatorar.

## 10. Segurança, limites e pacing

- Nenhum serviço de bypass de captcha. Captcha → `aguardando_humano`, resolvido pelo operador.
- Senhas, números e blobs: criptografados em repouso com o Fernet existente (`security.py`).
- Pacing conservador (padrão sugerido: 1 criação a cada 10–15 min por proxy, poucas
  contas/hora por lote) — configurável no painel, com trava de canário e de quarentena.
- Respeito integral aos limites e políticas do Instagram e dos provedores de SMS; os
  Termos de cada plataforma valem (mesma nota legal do README do Nitro).
- `verify-session` do Nitro é usado como checagem final antes de marcar `pronta`.

## 11. Isolamento e falhas

- Worker da fábrica em thread própria, tabelas próprias: queda do navegador **não**
  afeta o scheduler de publicação, e vice-versa (mesmo padrão de isolamento do Nitro).
- Esperas de 1h = `resume_at` persistido + ciclo curto do worker; reinício não perde nada.
- Retries por etapa com backoff e teto; esgotou → `erro_<etapa>` + aviso Telegram.
- Toda chamada HTTP ao sms-receiver com timeout e tratamento de erro por etapa.

## 12. SaaS (futuro)

A fábrica nasce no Nitro caseiro. Quando for ao SaaS (`git merge main`, **só quando o
operador mandar**), entram `billing_limits.check_new_account` e limite de calendário
antes de cada criação/ativação — as travas já existem e são chamadas nos mesmos pontos
do router de contas atual.

## 13. Spike — validar a criação antes de qualquer interface

**Objetivo:** provar ponta a ponta, em ambiente real, que dá para criar conta **só com
SMS** e entregar a sessão dentro do Nitro. Roda no servidor de casa (rede + sms-receiver
+ chip), não no sandbox.

1. Escolher mecanismo de signup (testar na ordem):
   a. fluxo web mobile via navegador automatizado (playwright);
   b. fluxo do app Android emulado;
   c. requisições no formato do app (avaliar só se a/b falharem).
2. Criar **2–3 contas de teste** com números comprados no sms-receiver (5sim/HeroSMS),
   proxy residencial/móvel atribuído e device/fingerprint distintos por conta.
3. Confirmar: código SMS chega via polling; perfil é editado (foto/bio/nome); sessão
   persiste e passa no `check_session` do fork.
4. Gravar a sessão em `pub_accounts` de teste e verificar no Nitro (`verify-session`).

**Critério de sucesso:** ≥1 conta criada, perfil configurado e sessão `valida` no Nitro,
sem intervenção além do esperado (captcha conta como intervenção registrada, não como falha).

**Critério de abandono/repensar:** nenhuma conta criada em 3 dias de tentativa, ou
verificação de e-mail obrigatória em 100% dos casos (nesse caso voltamos com e-mail real).

**Entregáveis do spike:** relatório do mecanismo vencedor, lista exata de passos/captchas
encontrados, tempos reais, e o esqueleto `signup.py` derivado dele.

## 14. Fases seguintes (após o spike)

1. Esqueleto do módulo + tabelas + máquina de estados + worker (sem navegador ainda).
2. Cliente SMS + atribuição de proxy + quarentena.
3. Signup (mecanismo do spike) + esperas + perfil.
4. Ativação no Nitro + painel (Factory.tsx) + Admin → Sistema.
5. Endurecimento: idempotência fim a fim, alertas, auditoria, pausa por erro.

## 15. Decisões em aberto

- `API_TOKEN` nas rotas `/api/vn/*` do sms-receiver: deixar como está (Tailscale) ou adicionar depois.
- Pacing padrão final (sugestão: 1 criação/10–15 min por proxy).
- Modo de username por prompt: usar a IA do Nitro (`gpt-4o-mini`, já integrada) ou prompt fixo do painel? (sugestão: reusar `services/ai.py` quando o plano tiver IA).
