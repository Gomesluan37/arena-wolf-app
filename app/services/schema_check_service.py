from __future__ import annotations

from app.database import format_supabase_exception, get_supabase_host, supabase

_SCHEMA_CHECKS = [
    {
        "label": "clientes",
        "table": "clientes",
        "columns": "id, nome, usuario, senha_hash, senha_algoritmo, saldo_horas, saldo_dinheiro, ultimo_login_em, deleted_at",
        "schema_file": "01-clientes.sql",
    },
    {
        "label": "funcionarios",
        "table": "funcionarios",
        "columns": "id, usuario, senha_hash, senha_algoritmo, ultimo_login_em, deleted_at",
        "schema_file": "02-funcionarios.sql",
    },
    {
        "label": "maquinas",
        "table": "maquinas",
        "columns": "id, nome, tipo, status, criado_em, atualizado_em, deleted_at",
        "schema_file": "03-maquinas.sql",
    },
    {
        "label": "sessoes",
        "table": "sessoes",
        "columns": "id, cliente_id, maquina_id, status, iniciada_em, encerrada_em",
        "schema_file": "04-sessoes.sql",
    },
    {
        "label": "vw_maquinas_estado_atual",
        "table": "vw_maquinas_estado_atual",
        "columns": "maquina_id, nome, status_operacional, sessao_atual_id",
        "schema_file": "04-sessoes.sql",
    },
    {
        "label": "recargas",
        "table": "recargas",
        "columns": "id, cliente_id, funcionario_id, tipo, quantidade_horas, valor_financeiro",
        "schema_file": "05-financeiro.sql",
    },
    {
        "label": "movimentacoes",
        "table": "movimentacoes",
        "columns": "id, tipo, categoria, valor, funcionario_id, metadata",
        "schema_file": "05-financeiro.sql",
    },
    {
        "label": "whatsapp_canais",
        "table": "whatsapp_canais",
        "columns": "id, nome, configuracao, deleted_at",
        "schema_file": "06-whatsapp-canais-e-contatos.sql",
    },
    {
        "label": "whatsapp_contatos",
        "table": "whatsapp_contatos",
        "columns": "id, canal_id, telefone_normalizado, wa_id, deleted_at",
        "schema_file": "06-whatsapp-canais-e-contatos.sql",
    },
    {
        "label": "whatsapp_conversas",
        "table": "whatsapp_conversas",
        "columns": "id, contato_id, status, aberta_em, encerrada_em",
        "schema_file": "07-whatsapp-conversas-e-mensagens.sql",
    },
    {
        "label": "whatsapp_mensagens",
        "table": "whatsapp_mensagens",
        "columns": "id, conversa_id, contato_id, provider_message_id, payload_bruto",
        "schema_file": "07-whatsapp-conversas-e-mensagens.sql",
    },
    {
        "label": "whatsapp_outbox",
        "table": "whatsapp_outbox",
        "columns": "id, contato_id, destino_normalizado, idempotency_key, status",
        "schema_file": "08-whatsapp-outbox-e-webhooks.sql",
    },
    {
        "label": "whatsapp_webhook_events",
        "table": "whatsapp_webhook_events",
        "columns": "id, canal_id, event_type, headers, status_processamento",
        "schema_file": "08-whatsapp-outbox-e-webhooks.sql",
    },
]


def _is_connectivity_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(
        token in message
        for token in (
            "10061",
            "connection refused",
            "recusou ativamente",
            "timeout",
            "timed out",
            "getaddrinfo failed",
            "name or service not known",
        )
    )


def run_schema_preflight() -> dict:
    checks = []
    missing_files = []

    for item in _SCHEMA_CHECKS:
        try:
            supabase.table(item["table"]).select(item["columns"]).limit(1).execute()
            checks.append({**item, "ok": True, "error": None})
        except Exception as exc:
            if _is_connectivity_error(exc):
                return {
                    "ok": False,
                    "kind": "connectivity",
                    "host": get_supabase_host(),
                    "checks": checks,
                    "missing_files": [],
                    "message": format_supabase_exception(exc, action="validar o schema do banco"),
                }

            checks.append({**item, "ok": False, "error": str(exc)})
            missing_files.append(item["schema_file"])

    missing_files = sorted(set(missing_files))
    failed_labels = [check["label"] for check in checks if not check["ok"]]

    if not failed_labels:
        return {
            "ok": True,
            "kind": "ok",
            "host": get_supabase_host(),
            "checks": checks,
            "missing_files": [],
            "message": f"Schema validado com sucesso em {get_supabase_host()}.",
        }

    preview = ", ".join(failed_labels[:5])
    if len(failed_labels) > 5:
        preview += ", ..."

    files_preview = ", ".join(missing_files)
    message = (
        f"Conectou ao Supabase ({get_supabase_host()}), mas o schema esperado nao foi encontrado.\n\n"
        f"Itens com problema: {preview}\n"
        f"Arquivos para aplicar: 00-init.sql, {files_preview}\n\n"
        "Se essas tabelas ja existem e so faltam colunas/campos novos, execute "
        "schema/migrations/04-partial-schema-repair.sql.\n"
        "Se for um banco novo, execute os SQLs em schema/ na ordem do schema/README.md."
    )

    return {
        "ok": False,
        "kind": "schema",
        "host": get_supabase_host(),
        "checks": checks,
        "missing_files": missing_files,
        "message": message,
    }
