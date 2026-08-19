# Legacy Migration

Esta pasta contem uma trilha de migracao do schema legado informado no contexto para o novo modelo definido em `schema/`.

## Arquivos

1. `00-legacy-helpers.sql`
2. `01-legacy-prechecks.sql`
3. `02-legacy-inplace-migration.sql`
4. `03-legacy-postcheck.sql`
5. `04-partial-schema-repair.sql`
6. `05-refresh-maquinas-view.sql`
7. `06-clientes-login.sql`

## Ordem recomendada

1. Fazer backup completo do banco.
2. Executar `00-legacy-helpers.sql`.
3. Executar `01-legacy-prechecks.sql`.
4. Corrigir qualquer erro apontado pelos prechecks.
5. Executar `02-legacy-inplace-migration.sql` em janela de manutencao.
6. Executar `03-legacy-postcheck.sql`.
7. Validar a aplicacao adaptada para o novo schema.

## Premissas importantes

- Esta migracao foi escrita para o schema legado exatamente como voce compartilhou.
- A migracao principal nao e idempotente; ela foi pensada para ser executada uma unica vez sobre o schema legado.
- Timestamps legados sem timezone sao interpretados como `America/Sao_Paulo`.
- `recargas.tipo = 'horas_por_saldo'` e migrado assumindo `R$ 10.00` por hora, alinhado com a regra atual do codigo.
- Quando existirem colunas legadas que deixam de existir no modelo novo, o valor antigo e preservado em `payload` ou `metadata` quando fizer sentido.

## O que a migracao faz

- Converte `funcionarios.senha text` para `funcionarios.senha_hash bytea`.
- Re-hasha senhas legadas em texto puro usando `pgcrypto`.
- Preserva hashes bcrypt legados armazenando seus bytes em `senha_hash`.
- Normaliza telefones de clientes e contatos de WhatsApp.
- Reconstroi uma sessao aberta se a maquina estiver marcada como `ocupada` sem registro em `sessoes`, desde que `cliente_id` e `inicio` existam.
- Remove `maquinas.cliente_id` e `maquinas.inicio`, passando a usar `sessoes` como fonte de verdade.
- Migra `recargas.valor` para `quantidade_horas` e `valor_financeiro`.
- Move dados legados de `cliente_id` em mensagens/outbox para `payload`.
- Cria a view `vw_maquinas_estado_atual`.

## O que os prechecks bloqueiam

- Usuarios duplicados em `funcionarios` ao comparar sem diferenciar maiusculas/minusculas.
- Senhas vazias.
- Cargos fora do conjunto permitido.
- Telefones ou emails duplicados em `clientes`.
- Sessoes orfas ou mais de uma sessao aberta por maquina.
- Maquinas ocupadas sem dados suficientes para reconstruir a sessao.
- Tipos de recarga fora do mapeamento suportado.
- Duplicidades criticas no modulo de WhatsApp.

## Observacoes

- O script principal usa `LOCK TABLE ... IN ACCESS EXCLUSIVE MODE`, entao execute em janela de manutencao.
- Eu nao rodei esses scripts contra uma instancia real aqui; revise e teste primeiro em staging com uma copia do banco.
- Depois da migracao, o codigo da aplicacao ainda precisa ser adaptado para o novo schema, especialmente login, sessao/maquinas e recargas.

## Repair parcial

- `04-partial-schema-repair.sql` e um script separado para banco parcialmente migrado.
- Ele nao substitui a migracao legada completa.
- Use esse repair quando:
  - algumas tabelas ja foram recriadas no modelo novo
  - outras ainda ficaram no modelo antigo
  - o diagnostico do app aponta colunas faltando em tabelas que ja existem
- O foco atual dele e corrigir, de forma idempotente e nao destrutiva:
  - `funcionarios`
  - `maquinas`
  - `sessoes`
  - `vw_maquinas_estado_atual`
- Em ambientes Supabase, os scripts ja consideram `extensions` no `search_path` para localizar funcoes do `pgcrypto`, como `crypt` e `gen_salt`.

## View operacional

- `05-refresh-maquinas-view.sql` recria `vw_maquinas_estado_atual` e `vw_maquinas_painel`.
- Use esse arquivo quando o banco ja estiver migrado e voce quiser atualizar no Supabase a visao que reflete o mesmo `status_atual` exibido pelo app e tambem uma leitura mais amigavel para operacao no Table Editor.

## Login de clientes

- `06-clientes-login.sql` adiciona `usuario`, `senha_hash`, `senha_algoritmo` e `ultimo_login_em` em `clientes`.
- O hash da senha e gerado pelo app com bcrypt no cadastro/edicao do cliente.
- Clientes antigos ficam sem senha ate serem editados manualmente no app.
