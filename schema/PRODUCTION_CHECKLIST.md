# Production Checklist

Checklist curta para validar o banco PostgreSQL, o backend e a operacao antes de subir a ARENA WOLF para producao.

## Banco

- Confirmar backup recente e restauracao testada em staging.
- Aplicar `schema/00-init.sql` ate `schema/08-whatsapp-outbox-e-webhooks.sql` na ordem.
- Se o ambiente veio de legado, executar a trilha de `schema/migrations/` e revisar os postchecks.
- Validar que `vw_maquinas_estado_atual` e `vw_maquinas_painel` existem e retornam dados coerentes.
- Conferir `funcionarios.senha_hash`, `sessoes.status`, `recargas.quantidade_horas` e `recargas.valor_financeiro`.
- Revisar indices principais com `EXPLAIN` nas consultas de dashboard, login, sessoes e WhatsApp.

## Seguranca

- Garantir `SUPABASE_URL`, `SUPABASE_KEY`, `OPENAI_API_KEY` e segredos de WhatsApp apenas em `.env` seguro.
- Revisar acesso do projeto Supabase e remover chaves antigas ou nao usadas.
- Planejar RLS para tabelas administrativas, financeiras e de atendimento.
- Habilitar auditoria de alteracoes sensiveis em `clientes`, `funcionarios`, `sessoes` e `movimentacoes`.

## Aplicacao

- Testar login com usuario novo e usuario legado migrado.
- Testar abertura e encerramento de sessao e conferir reflexo em `sessoes` e nas views de maquinas.
- Testar recarga de horas, recarga em dinheiro e conversao de saldo para horas.
- Testar dashboard, caixa e relatorios com dados reais de homologacao.
- Confirmar que o cronometro das maquinas continua atualizando apos reiniciar o app.

## WhatsApp

- Validar webhook `GET` e `POST` com assinatura.
- Confirmar criacao de `whatsapp_contatos`, `whatsapp_conversas`, `whatsapp_mensagens` e `whatsapp_webhook_events`.
- Testar fila de envio em `whatsapp_outbox` e chaves de idempotencia.
- Validar sugestao de resposta com OpenAI e envio manual da resposta.

## Operacao

- Definir janela de manutencao para migrations com `LOCK TABLE`.
- Monitorar erros do backend, falhas de webhook e tempo de resposta do Supabase.
- Planejar retencao de payload bruto em mensagens e webhooks.
- Documentar procedimento de rollback funcional e rollback de dados.

## Proximas camadas recomendadas

- Triggers de auditoria por tabela.
- RLS por perfil operacional.
- Particionamento futuro de `whatsapp_mensagens`, `whatsapp_webhook_events` e `movimentacoes`.
- Jobs de limpeza e arquivamento.
