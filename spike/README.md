# Spike — criar conta no Instagram só com SMS (validação ponta a ponta)

Prova, em ambiente real, que dá para: **comprar número no sms-receiver → criar a
conta só com SMS → configurar bio/foto → guardar a sessão no formato exato do
`session_data` do Nitro**.

Roda **no servidor de casa** (rede Tailscale + sms-receiver no ar). **Não roda no
sandbox** (sem rede). Uma conta por execução — custo real de SMS, poucos reais.

## Resultados do spike até agora (2026-11-13/14)

Matriz completa testada (custo total ~US$ 0,10 — falhas não cobram):

- **Pipeline 100% pronto:** compra de SMS (favoritos/teto/fallback por taxa),
  fluxo do navegador (phone e e-mail, todas as telas mapeadas), proxy residencial
  sticky + ponte SOCKS5, leitores automáticos de código (Outlook+TOTP e caixa
  própria via GET) e **criação pela API do app** (o fork instagrapi TEM signup:
  `signup()` legado por SMS, `signup_caa_email` e e-mail legado).
- **Bloqueio final identificado:** o Instagram NÃO entrega o código de criação
  (nem SMS nem e-mail) — 9 números de 2 provedores (5sim VoIP e HeroSMS), 4 IPs
  residenciais, 2 canais (navegador restringe com "We restrict certain
  activity"; a API do app aceita tudo com 200 mas o código não chega).
  Caminhos mortos: `signup_caa_email` (endpoint removido pelo IG — 404) e
  e-mail para caixa própria (aceito com 200, entrega nunca chega).
- **O que falta provar:** entrega em número FÍSICO real (o chip via SMS Gateway
  for Android) — único canal ainda não testado; e/ou criação assistida
  (humano cria, a automação faz todo o resto).

## ⚠️ Lição crítica — rate limit silencioso do IG no cadastro

Depois de muitas tentativas, o Instagram responde o formulário com
**"Please wait a few minutes before you try again"** (ou "We restrict certain
activity") **sem enviar código nenhum** — a tela parece normal e o script fica
esperando um código que nunca existiu.

**Regras para nunca mais cair nisso:**

1. **SEMPRE ler o texto da página após o Submit** e procurar por:
   `wait a few minutes`, `try again`, `restrict certain activity`,
   `tente novamente`. Se aparecer → abortar NA HORA (nenhum código foi enviado)
   e esperar cooldown (40–60 min).
2. **Ambiente limpo por tentativa**: perfil de navegador NOVO a cada execução
   (nada de reusar `user-data-dir` entre tentativas) + IP novo (proxy com
   sessão nova, ou sem proxy).
3. **Tentativa única** — nunca loops de criação em sequência no mesmo ambiente.
4. O teste manual do operador (navegador pessoal, 1 número 5sim Argentina)
   FUNCIONOU com código por SMS — a receita de referência é: formulário
   desktop `emailsignup`, número argentina, SMS, ambiente limpo.

## O que o script NÃO faz (limites e políticas)

- **Nada de bypass de captcha.** Captcha/desafio que aparecer → o script para,
  tira print e espera **você** resolver na janela do navegador (ENTER continua).
- Não cria e-mail, não roda múltiplas contas em paralelo, não usa serviço
  anti-deteção. Navegador normal (Chromium) com viewport/user-agent de celular.
- Se o Instagram exigir e-mail obrigatório, o spike registra isso no
  `result.json` — é o critério de abandono da proposta (seção 13).

## 1. Preparar (uma vez)

```bash
cd spike
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-spike.txt
playwright install chromium
cp config.example.json config.json
# editar config.json:
#   - sms_receiver_url: IP Tailscale do host onde roda o sms-receiver (porta 3100)
#   - provider: o provedor que VOCÊ escolheu (ex.: "5sim") — não existe modo auto
#   - country: o país que você escolher (qualquer um, ex.: "usa" — nada fixo em Brasil)
#   - operator: "any" ou a operadora específica
#   - max_custo: teto de preço da compra (padrão 0.1) — o script aborta ANTES
#     de comprar se a combinação escolhida estiver mais cara que isso
#   - proxy: "" para sair pelo IP de casa (recomendado no 1º teste) ou
#            "socks5://usuario:senha@host:porta"
#   - username, full_name, password, birthday (>= 18 anos), bio
#   - profile_pic: caminho de um avatar.jpg real na pasta spike/
```

## 2. Testar o ambiente (sem gastar nada)

```bash
. .venv/bin/activate
python run_spike.py --mode check
```

Esperado: `health ok`, provedores com saldo, seus **favoritos do sms-receiver**
cruzados com preço/taxa/estoque ("provedor|país|operadora → custo, taxa, estoque")
e `chromium ok`. Escolha sua combinação olhando essa lista e ponha em
`config.json` antes do spike completo.

## 3. Spike completo

```bash
python run_spike.py
```

O navegador abre (headful). Fluxo esperado:

1. Compra do número na combinação escolhida (provider/country/operator do config).
2. Cadastro no Instagram: telefone → nome → username → senha → nascimento → código SMS.
3. O código chega sozinho (o script consulta o sms-receiver a cada 5s e preenche).
4. Telas pós-criação ("salvar login", contatos) são dispensadas quando possível.
5. Sessão: cookies salvos → fork instagrapi `login_by_sessionid` → bio + foto →
   `get_settings()` salvo em `session_settings.json` → sessão reidratada e validada.
6. Pedido SMS encerrado com `finish`.

**Modo humano:** qualquer tela fora do esperado (selectors não casaram, captcha,
"adicionar e-mail", layout novo) → o script tira print, despeja o texto da tela e
pausa. Você resolve a etapa na janela do navegador e tecla ENTER. **É o
comportamento normal do spike, não um bug** — o objetivo é descobrir o fluxo real.

## 4. Colar os resultados de volta

Tudo fica em `out/<timestamp>/`:

- `result.json` — resumo estruturado (stages, notes, ok/falha)
- `spike.log` — log completo
- `*.png` / `*.txt` — prints e texto de cada etapa (inclusive as de modo humano)
- `cookies.json` / `session_settings.json` — **não cole o conteúdo inteiro**
  (sessão real); só confirme que foram gerados e os tamanhos

Cole aqui: o `result.json`, as últimas ~80 linhas do `spike.log` e diga quais
prints mostram telas diferentes do fluxo esperado. Com isso decidimos o mecanismo
do `signup.py` definitivo.

## 5. Critérios (da proposta)

- **Sucesso:** ≥1 conta criada, perfil configurado e sessão `valida` — sem
  intervenção além do esperado (captcha registrado como intervenção, não falha).
- **Repensar:** zero contas em 3 dias de tentativa, ou e-mail obrigatório em 100%
  dos casos (aí voltamos com e-mail real — o campo opcional já está previsto).
