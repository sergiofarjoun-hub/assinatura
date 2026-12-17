---
name: email-pre-renovacao
description: >
  Prepara e (só com autorização explícita) envia o e-mail de pré-renovação da
  Hamsa para clientes de saúde cuja apólice vence em ~30 dias (D-30): o plano
  do cliente em "bolinhas" e a retrospectiva do ANO DE APÓLICE que está
  acabando (não do ano-calendário), com CTA "Quer viajar tranquilo? Adiantar
  a renovação". Use quando o Sergio pedir "e-mail de pré-renovação", "avisar
  clientes que vencem em 30 dias", "retrospectiva da apólice", "rodar o D-30"
  ou quando uma tarefa agendada disparar. Sempre começa em DRY-RUN (rascunhos
  no Gmail + relatório), nunca envia sozinho.
---

# E-mail de pré-renovação D-30 (Hamsa)

## 0. Regras inegociáveis (valem acima de tudo)

Esta skill **muda coisas fora do Claude** (e-mail para cliente), então segue o
ritual do Sergio para tarefas com mutação:

1. **Dry-run primeiro**: gerar *rascunhos* no Gmail + um rascunho-relatório
   para `sergio@hamsa.group`. **Nada é enviado nesta fase.**
2. **Parar e esperar autorização explícita** ("pode deploy"). Essa frase
   significa "envie AGORA exatamente o que está nos rascunhos validados" e
   autoriza **uma execução**. Qualquer mudança (texto, cliente, dado) volta ao
   dry-run.
3. **Executar UMA vez.** Verificar o resultado.
4. **Criar o segundo rascunho** para `sergio@hamsa.group` com o resumo final
   (quem foi, quem falhou, quem foi pulado e por quê).
5. **1 falha de envio = PARAR.** Não reenviar em laço, não "tentar de novo
   diferente". Reportar e esperar o Sergio.
6. **Tarefa agendada** (cron/loop) executa **somente os passos 1 a 4 da seção
   3 (dry-run)**. Nunca o envio.
7. **Nunca escrever no NAS nem na planilha** (leitura apenas). Marcar coluna P
   é outra skill (`marcar-email-drafts`) com autorização própria.
8. **Imports só adicionam**; nunca sobrescrever dado existente.
9. **Remetente dos e-mails aos clientes: `concierge@chamsa.com.br`** (e Reply-To
   o mesmo; o botão do e-mail abre uma mensagem para esse endereço). O
   relatório e o resumo vão para `sergio@hamsa.group`, não para clientes.
10. Falar com o Sergio em português, "você". Sem palavrão.

## 1. O que o e-mail é (e o que NÃO é)

- **Retrospectiva do ano de apólice** = do início da vigência atual
  (`inicio_apolice`) até o vencimento (`data_vencimento`). **Não é 2026 nem
  ano-calendário.** Os textos usam "Seu ano de apólice em retrospectiva",
  "De DD/MM/AAAA a DD/MM/AAAA".
- Duas versões, escolhidas por cliente pelo script:
  - **com_reembolso**: 8 bolinhas do plano + 4 da retrospectiva (apresentado,
    devolvido, em análise, atendimentos) + CTA.
  - **sem_reembolso**: só as bolinhas do plano + CTA. Vale para quem não
    apresentou reembolso no ano de apólice **ou** quando a fonte de
    reembolsos não está disponível (e o relatório avisa).
- **Nunca** dado clínico: nada de diagnóstico, médico, procedimento. Só
  valores agregados e contagens (LGPD).
- CTA: "Quer viajar tranquilo? Deixe tudo já resolvido antes de embarcar. Quer
  adiantar a sua renovação? É só falar."

## 2. Contexto de execução

- Roda no **Claude Code local no Mac do Sergio** (precisa ler a planilha em
  `~/SERVER/...`). Numa sessão de nuvem não há acesso à planilha: **pare e
  diga isso**, não invente dados.
- Antes de tocar em qualquer coisa do NAS/planilha, consulte a skill
  `infra-hamsa` (caminhos canônicos). Leitura é livre; escrita não é desta skill.
- Fuso: `America/Sao_Paulo`. Pegue a data com `TZ=America/Sao_Paulo date`.

## 3. Fluxo

### Passo 0 — Pré-requisitos (parar se faltar)

| Item | Onde | Se faltar |
|---|---|---|
| Mapeamento de colunas confirmado | `references/mapeamento-planilha.json` | 1ª execução: ler o **cabeçalho** da aba `SAUDE - ATIVOS`, propor o mapeamento ao Sergio, esperar OK, então gravar. Não adivinhar coluna |
| Regras por seguradora verificadas | `references/regras-seguradoras.json` | Campo `null` = bolinha omitida. Nunca preencher de memória |
| URL pública das imagens (https) | parâmetro `--base-url` | Sem ela o e-mail sai com imagem quebrada. **Parar e perguntar onde hospedar** `assets/` (hoje não definido) |
| Remetente `concierge@chamsa.com.br` disponível no Gmail conectado (alias "Enviar como" ou conta própria) | Gmail do Sergio, Configurações > Contas | Criar 1 rascunho-teste e conferir o campo De. Se sair de outro endereço, **parar e avisar**: não enviar a cliente por outro remetente |
| Gmail com rascunho HTML | `mcp__Gmail__create_draft` | Criar 1 rascunho-teste só para o Sergio e confirmar que o HTML renderiza antes de qualquer lote |

### Passo 1 — Selecionar candidatos (somente leitura)

Na aba `SAUDE - ATIVOS`, cliente entra se **todas** forem verdade:

- `data_vencimento − hoje` está em **30 dias** (rotina diária) — ou entre 25 e
  30 dias, como recuperação de dia perdido, **se ainda não foi processado**;
- apólice ativa e **pagamento regular segundo o portal da seguradora**. Esta
  skill **não consulta portais** (login é manual: 2FA/captcha, nunca
  automatizar). A fonte é a coluna Q, que a skill `validar-pagamentos`
  preenche a partir dos portais. Antes do dry-run, confirmar com o Sergio
  que `validar-pagamentos` rodou **recentemente** (se a planilha não
  registra a data da última validação, perguntar). Valores da Q: usar
  exatamente os que `validar-pagamentos` grava, sem reinterpretar. Cliente
  com pagamento pendente/divergente **não recebe este e-mail** (não faz
  sentido "viajar tranquilo" com apólice em risco): vai para o relatório como
  "pagamento a resolver";
- e-mail do cliente preenchido e válido;
- **não houve envio anterior** para este ciclo: buscar no Gmail
  (`search_threads`) pelo marcador `Hamsa/Pre-renovacao-D30` + destinatário +
  mesmo `data_vencimento`;
- sem pedido de descadastro ("sair") registrado.

Quem não entra vai para o relatório com o motivo (nunca some em silêncio).

### Passo 2 — Montar os dados de cada cliente

Preencher o JSON no formato de `assets/exemplo-cliente.json`:

- da planilha: nome, seguradora, `inicio_apolice`, `data_vencimento`,
  `qtd_pessoas`, `limite_anual`, `franquia`;
- de `regras-seguradoras.json`: prazos, telemedicina, telefone de emergência
  e `franquia_isenta_hospitais` (só se confirmado para aquela seguradora/plano);
- `dias` = dias até o vencimento (calcule, não copie);
- `retro`: valores do **ano de apólice** (`inicio_apolice` → `data_vencimento`)
  vindos da fonte de reembolsos. Se a fonte não está mapeada (`onde: null`),
  deixe `retro: null` e registre o aviso. **Não estimar.**
- Validar: devolvido + em análise ≤ apresentado; datas coerentes; valores
  não negativos. Inconsistência = cliente vai para "revisão manual" no relatório.

### Passo 3 — Renderizar e criar rascunhos (DRY-RUN)

```bash
python3 -I scripts/render_email.py dados_cliente.json \
  --out saida/<cliente>.html --base-url https://<host-publico>/assets
```

- O script **recusa** gerar e-mail sem `--base-url` https, ou com menos de 4
  bolinhas do plano com dado confiável (nesse caso: revisão manual).
- A saída JSON informa `versao`, `assunto`, bolinhas omitidas e avisos.
- Criar **um rascunho por cliente** com `mcp__Gmail__create_draft`
  (De = `concierge@chamsa.com.br`, destinatário = e-mail do cliente, assunto = o do script, corpo = HTML).
  **Não usar** `send_message`/`reply`/`forward` nesta fase.
- Gerar também a prévia (`--preview`) e, se ajudar, um PNG, para o Sergio
  olhar o visual.

### Passo 4 — Relatório do dry-run (rascunho para `sergio@hamsa.group`)

Um rascunho com tabela: cliente · seguradora · vencimento · versão
(com/sem reembolso) · bolinhas omitidas · avisos · link do rascunho.
Abaixo, lista de pulados (motivo) e de revisão manual. Termine com:

> **Aguardando "pode deploy" para enviar os N rascunhos acima, uma única vez.**

**PARE aqui.** Responda ao Sergio resumindo o relatório e pergunte se
autoriza. Uma tarefa agendada termina neste passo.

### Passo 5 — Execução (somente após "pode deploy" nesta conversa)

- Conferir que os rascunhos continuam iguais aos do relatório.
- Enviar **uma vez** cada rascunho. Ao enviar, aplicar o rótulo Gmail
  `Hamsa/Pre-renovacao-D30` (criar se não existir) na conversa — é isso que
  impede reenvio no ciclo.
- Primeira falha → **parar o lote**, reportar, não insistir.

### Passo 6 — Fechamento

Criar o **segundo rascunho** para `sergio@hamsa.group`: enviados, falhas,
pulados, link dos threads. Informar o Sergio. Oferecer (sem executar)
rodar `marcar-email-drafts` para marcar a coluna P — essa skill tem a
autorização dela.

## 4. Textos que o script gera (para o Sergio revisar)

- Assunto com retrospectiva: `Sua apólice renova em {dias} dias: seu ano em resumo`
- Assunto sem retrospectiva: `Sua apólice renova em {dias} dias: tudo o que você precisa saber`
- Topo: `Olá, {nome}` / `Faltam {dias} dias para a renovação do seu plano`
- Seções: `O que você precisa saber do seu plano` e
  `Seu ano de apólice em retrospectiva` (com `De {início} a {vencimento}`)
- Rodapé: descadastro por resposta "sair" (tratar a resposta como opt-out).

## 5. Pendências abertas (não resolvidas — não improvisar)

1. **Fonte dos reembolsos** (apresentado/devolvido/em análise/atendimentos por
   ano de apólice): provável app Claims no NAS; não confirmado.
2. **Colunas da planilha** além de P e Q.
3. **Regras por seguradora** (pré-autorização, prazo de reembolso,
   telemedicina, emergência) e **isenção de franquia Samaritano/Einstein**.
4. **Hospedagem pública** de `assets/` (https).
5. **Idioma**: clientes que não leem português precisam de versão em inglês
   (ainda não existe).
6. Integração futura com `comunicacao/` (fila + consentimento LGPD): hoje o
   envio é por Gmail com rótulo; a fila do módulo substitui isso quando existir.
