# Schema PostgreSQL Production-Ready

Este diretorio contem uma versao reorganizada e mais robusta do banco de dados da ARENA WOLF para operacao de lan house/cyber cafe com integracao completa de WhatsApp Business.

## Ordem de execucao

1. `00-init.sql`
2. `01-clientes.sql`
3. `02-funcionarios.sql`
4. `03-maquinas.sql`
5. `04-sessoes.sql`
6. `05-financeiro.sql`
7. `06-whatsapp-canais-e-contatos.sql`
8. `07-whatsapp-conversas-e-mensagens.sql`
9. `08-whatsapp-outbox-e-webhooks.sql`

## Principais mudancas

### 1. Seguranca de credenciais

- `funcionarios.senha` foi substituida por `senha_hash bytea`.
- Foi adicionada a coluna `senha_algoritmo` para explicitar o formato do hash.
- Recomendacao de uso:
  - aplicacao: `bcrypt.hashpw(...)` e armazenar os bytes em `senha_hash`
  - alternativa SQL com `pgcrypto`: `convert_to(crypt('senha', gen_salt('bf')), 'UTF8')`

### 2. Dinheiro e valores com precisao fixa

- Todos os valores monetarios passaram para `numeric(12,2)`.
- `movimentacoes.valor`, `clientes.saldo_dinheiro`, `sessoes.valor_cobrado` e `recargas.valor_financeiro` usam escala fixa.
- A tabela `recargas` foi remodelada para separar:
  - `quantidade_horas`
  - `valor_financeiro`

Isso elimina a ambiguidade antiga do campo `valor`, que ora representava dinheiro, ora horas.

### 3. Timestamps padronizados

- Todas as tabelas tem `criado_em` e `atualizado_em` em `timestamptz`.
- O default e sempre `timezone('utc', now())`.
- Todas as tabelas possuem trigger para atualizacao automatica de `atualizado_em`.

### 4. Normalizacao de maquinas e sessoes

- Os campos `maquinas.cliente_id` e `maquinas.inicio` foram removidos do novo desenho.
- A fonte de verdade da ocupacao atual passou a ser `sessoes` com `status = 'aberta'`.
- Existe um indice unico parcial que garante apenas uma sessao aberta por maquina.
- Foi criada a view `vw_maquinas_estado_atual` para facilitar consultas operacionais sem reintroduzir duplicacao perigosa.
- Foi criada a view `vw_maquinas_painel` para consultas administrativas mais amigaveis no Table Editor.
- `maquinas.status` passou a representar apenas o estado operacional da estacao:
  - `disponivel`
  - `manutencao`
  - `indisponivel`
  - `inativa`

### Consultando o mesmo status do app no Supabase

- Para ver no Table Editor o mesmo conceito de `livre` e `ocupada` exibido na UI, consulte `vw_maquinas_estado_atual` em vez da tabela `maquinas`.
- A view agora expoe colunas mais diretas para operacao:
  - `id`
  - `status_atual`
  - `status_operacional`
  - `cliente_atual_nome`
  - `inicio_sessao_atual_em`
  - `inicio_sessao_atual_local_em`
  - `tempo_decorrido_min`
  - `tempo_decorrido_horas`
- Para uma leitura ainda mais amigavel em operacao, use `vw_maquinas_painel`, que ja traz:
  - `status`
  - `cliente`
  - `tempo_decorrido_hms`
  - `tempo_decorrido_horas`
- Query util:
  - `select id, nome, tipo, status_atual, status_operacional, cliente_atual_nome, inicio_sessao_atual_local_em, tempo_decorrido_min, tempo_decorrido_horas from public.vw_maquinas_estado_atual order by nome;`
  - `select id, nome, tipo, status, cliente, inicio_sessao_atual_local_em, tempo_decorrido_hms from public.vw_maquinas_painel order by nome;`

### 5. Integridade referencial reforcada

- Foram adicionadas FKs ausentes em `sessoes`.
- Foram adicionados vinculos entre financeiro e operacao:
  - `movimentacoes.recarga_id`
  - `movimentacoes.sessao_id`
- Nas mensagens do WhatsApp, a consistencia entre `conversa_id` e `contato_id` e validada por FK composta.

### 6. Unicidade e performance

- Foram criadas `UNIQUE` constraints e indices importantes:
  - `clientes.telefone`
  - `clientes.email`
  - `funcionarios.usuario`
  - `whatsapp_contatos (canal_id, telefone_normalizado)`
  - `whatsapp_conversas` com uma conversa aberta por contato
  - `whatsapp_mensagens.provider_message_id`
  - `whatsapp_outbox.idempotency_key`
- Indices por data, status e FKs foram adicionados nas tabelas mais consultadas.

### 7. Soft delete

- `deleted_at` foi aplicado em tabelas mestre onde faz sentido:
  - `clientes`
  - `funcionarios`
  - `maquinas`
  - `whatsapp_canais`
  - `whatsapp_contatos`

Ele nao foi aplicado nas tabelas historicas/transacionais, onde o ideal e preservar trilha completa e evitar ambiguidades de auditoria.

## Impactos de migracao

### Ajustes necessarios na aplicacao

- `funcionarios.senha` precisa ser migrada para `funcionarios.senha_hash`.
- O codigo que hoje depende de `maquinas.cliente_id` e `maquinas.inicio` deve passar a:
  - consultar `sessoes` abertas
  - ou usar `vw_maquinas_estado_atual`
- A logica que grava `recargas.valor` deve passar a preencher:
  - `quantidade_horas`
  - `valor_financeiro`
  - `tipo`

### Estrategia sugerida de rollout

1. Criar as novas estruturas em ambiente de staging.
2. Migrar dados legados com scripts de transformacao.
3. Adaptar aplicacao para os novos campos.
4. Validar relatorios, login, sessoes e fluxo de WhatsApp.
5. So entao promover para producao.

## Proximos passos recomendados

- Adicionar trilhas de auditoria por tabela com triggers dedicadas.
- Implementar RLS para separar acesso administrativo, operacional e integracao.
- Particionar futuramente:
  - `whatsapp_mensagens`
  - `whatsapp_webhook_events`
  - `movimentacoes`
- Criar politicas de retencao/arquivamento para payloads brutos.
- Adicionar migrations idempotentes de dados para senhas legadas, recargas antigas e sessoes em aberto.
- Criar views de reporting financeiro e operacional para dashboards.
- Seguir a checklist de [`PRODUCTION_CHECKLIST.md`](./PRODUCTION_CHECKLIST.md) antes do go-live.

## Migracao do legado

- A trilha de migracao do schema antigo para este modelo esta em `schema/migrations/`.
- Execute primeiro os prechecks, depois a migracao principal e por fim os postchecks.

## Banco parcialmente migrado

- Se o banco ja recebeu parte dos arquivos novos, mas ainda ficou com tabelas antigas ou colunas faltando, nao basta reexecutar `02-funcionarios.sql` ou `04-sessoes.sql`.
- Nesse caso, rode:
  - `00-init.sql` se ainda nao tiver sido aplicado
  - `schema/migrations/04-partial-schema-repair.sql`
- Esse repair script foi feito para cenarios como:
  - `funcionarios` ainda com `senha` e sem `senha_hash`
  - `maquinas` sem `atualizado_em`
  - `sessoes` ainda com `inicio`/`fim` e sem `status`/`iniciada_em`/`encerrada_em`
  - view `vw_maquinas_estado_atual` divergente do modelo novo
