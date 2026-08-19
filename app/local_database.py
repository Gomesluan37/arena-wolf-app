from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_db_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return 1 if value else 0
    return value


def _from_db_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


class LocalSQLiteClient:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("pragma foreign_keys = on")
        return conn

    def table(self, table_name: str) -> "LocalSQLiteQuery":
        return LocalSQLiteQuery(self, table_name)

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                create table if not exists clientes (
                    id text primary key,
                    nome text not null,
                    usuario text,
                    senha_hash text,
                    senha_algoritmo text not null default 'bcrypt',
                    telefone text,
                    email text,
                    saldo_horas real not null default 0,
                    saldo_dinheiro real not null default 0,
                    whatsapp_opt_in integer not null default 0,
                    whatsapp_opt_in_at text,
                    whatsapp_opt_out_at text,
                    whatsapp_ultimo_contato_em text,
                    whatsapp_observacoes text,
                    ultimo_login_em text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists funcionarios (
                    id text primary key,
                    usuario text not null unique,
                    senha_hash text not null,
                    senha_algoritmo text not null default 'bcrypt',
                    nome text not null,
                    cargo text not null default 'admin',
                    ultimo_login_em text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists maquinas (
                    id text primary key,
                    nome text not null,
                    tipo text not null default 'PC',
                    status text not null default 'disponivel',
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists sessoes (
                    id text primary key,
                    cliente_id text not null,
                    maquina_id text not null,
                    funcionario_abertura_id text,
                    funcionario_encerramento_id text,
                    status text not null default 'aberta',
                    iniciada_em text not null,
                    encerrada_em text,
                    tempo_usado_min real,
                    valor_cobrado real not null default 0,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists recargas (
                    id text primary key,
                    cliente_id text not null,
                    funcionario_id text,
                    tipo text not null,
                    quantidade_horas real,
                    valor_financeiro real,
                    origem text not null default 'manual',
                    descricao text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists movimentacoes (
                    id text primary key,
                    tipo text not null,
                    categoria text not null,
                    valor real not null default 0,
                    descricao text,
                    cliente_id text,
                    funcionario_id text,
                    recarga_id text,
                    sessao_id text,
                    metadata text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists whatsapp_canais (
                    id text primary key,
                    nome text,
                    phone_number_id text,
                    display_phone_number text,
                    configuracao text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists whatsapp_contatos (
                    id text primary key,
                    canal_id text,
                    cliente_id text,
                    telefone text,
                    telefone_normalizado text,
                    wa_id text,
                    nome_perfil text,
                    nome_exibicao text,
                    status text default 'lead',
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists whatsapp_conversas (
                    id text primary key,
                    contato_id text,
                    cliente_id text,
                    funcionario_responsavel_id text,
                    status text default 'aberta',
                    aberta_em text,
                    encerrada_em text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists whatsapp_mensagens (
                    id text primary key,
                    conversa_id text,
                    contato_id text,
                    cliente_id text,
                    direcao text,
                    tipo text,
                    texto text,
                    provider_message_id text,
                    wa_message_id text,
                    payload_bruto text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists whatsapp_outbox (
                    id text primary key,
                    conversa_id text,
                    contato_id text,
                    cliente_id text,
                    tipo text,
                    destino text,
                    destino_normalizado text,
                    texto text,
                    payload text,
                    idempotency_key text unique,
                    status text default 'pendente',
                    tentativas integer default 0,
                    enviar_apos text,
                    enviado_em text,
                    erro text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists whatsapp_webhook_events (
                    id text primary key,
                    canal_id text,
                    event_type text,
                    provider_event_id text,
                    wa_message_id text,
                    headers text,
                    payload text,
                    status_processamento text,
                    erro text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists wolf_pc_security (
                    id text primary key,
                    machine_id text,
                    computer_name text not null unique,
                    current_user text,
                    mode text not null default 'unknown',
                    client_mode integer not null default 0,
                    maintenance_mode integer not null default 0,
                    usb_storage_enabled integer not null default 0,
                    policy_version text,
                    installed_policy_version text,
                    policy_status text not null default 'unknown',
                    protections_total integer not null default 0,
                    protections_active integer not null default 0,
                    last_policy_apply text,
                    last_security_check text,
                    last_heartbeat text,
                    last_error text,
                    status text not null default 'offline',
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists wolf_pc_security_commands (
                    id text primary key,
                    computer_name text not null,
                    command text not null,
                    status text not null default 'pending',
                    requested_by text,
                    requested_at text not null,
                    started_at text,
                    finished_at text,
                    payload text,
                    result text,
                    error text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create table if not exists wolf_pc_security_logs (
                    id text primary key,
                    computer_name text not null,
                    current_user text,
                    action text not null,
                    origin text,
                    policy_version text,
                    success integer not null default 0,
                    details text,
                    error text,
                    criado_em text not null,
                    atualizado_em text not null,
                    deleted_at text
                );

                create unique index if not exists clientes_usuario_unique_idx
                    on clientes (usuario)
                    where usuario is not null and deleted_at is null;

                create unique index if not exists clientes_telefone_unique_idx
                    on clientes (telefone)
                    where telefone is not null and deleted_at is null;

                create unique index if not exists clientes_email_unique_idx
                    on clientes (email)
                    where email is not null and deleted_at is null;

                create view if not exists vw_maquinas_estado_atual as
                select
                    m.id as maquina_id,
                    m.id as id,
                    m.nome,
                    m.tipo,
                    m.status as status_operacional,
                    case
                        when m.status in ('manutencao', 'indisponivel', 'inativa') then m.status
                        when s.id is not null then 'ocupada'
                        else 'livre'
                    end as status,
                    s.id as sessao_atual_id,
                    s.cliente_id as cliente_atual_id,
                    s.cliente_id as cliente_id,
                    s.iniciada_em as inicio_sessao_atual_em,
                    s.iniciada_em as inicio,
                    c.nome as cliente_atual_nome,
                    c.nome as cliente_nome,
                    m.criado_em,
                    m.atualizado_em,
                    m.deleted_at
                from maquinas m
                left join sessoes s
                    on s.maquina_id = m.id
                   and s.status = 'aberta'
                   and s.deleted_at is null
                left join clientes c
                    on c.id = s.cliente_id
                where m.deleted_at is null;
                """
            )
            self._migrate_clientes_unique_constraints(conn)
            self._migrate_simple_local_foreign_keys(conn)
            self._seed_maquinas(conn)

    def _migrate_clientes_unique_constraints(self, conn: sqlite3.Connection) -> None:
        row = conn.execute(
            "select sql from sqlite_master where type = 'table' and name = 'clientes'"
        ).fetchone()
        table_sql = (row[0] or "").lower() if row else ""
        if "usuario text unique" not in table_sql and "telefone text unique" not in table_sql:
            return

        conn.executescript(
            """
            pragma foreign_keys = off;

            drop view if exists vw_maquinas_estado_atual;

            alter table clientes rename to clientes_old_unique;

            create table clientes (
                id text primary key,
                nome text not null,
                usuario text,
                senha_hash text,
                senha_algoritmo text not null default 'bcrypt',
                telefone text,
                email text,
                saldo_horas real not null default 0,
                saldo_dinheiro real not null default 0,
                whatsapp_opt_in integer not null default 0,
                whatsapp_opt_in_at text,
                whatsapp_opt_out_at text,
                whatsapp_ultimo_contato_em text,
                whatsapp_observacoes text,
                ultimo_login_em text,
                criado_em text not null,
                atualizado_em text not null,
                deleted_at text
            );

            insert into clientes (
                id, nome, usuario, senha_hash, senha_algoritmo, telefone, email,
                saldo_horas, saldo_dinheiro, whatsapp_opt_in, whatsapp_opt_in_at,
                whatsapp_opt_out_at, whatsapp_ultimo_contato_em, whatsapp_observacoes,
                ultimo_login_em, criado_em, atualizado_em, deleted_at
            )
            select
                id, nome, usuario, senha_hash, senha_algoritmo, telefone, email,
                saldo_horas, saldo_dinheiro, whatsapp_opt_in, whatsapp_opt_in_at,
                whatsapp_opt_out_at, whatsapp_ultimo_contato_em, whatsapp_observacoes,
                ultimo_login_em, criado_em, atualizado_em, deleted_at
            from clientes_old_unique;

            drop table clientes_old_unique;

            create unique index if not exists clientes_usuario_unique_idx
                on clientes (usuario)
                where usuario is not null and deleted_at is null;

            create unique index if not exists clientes_telefone_unique_idx
                on clientes (telefone)
                where telefone is not null and deleted_at is null;

            create unique index if not exists clientes_email_unique_idx
                on clientes (email)
                where email is not null and deleted_at is null;

            create view if not exists vw_maquinas_estado_atual as
            select
                m.id as maquina_id,
                m.id as id,
                m.nome,
                m.tipo,
                m.status as status_operacional,
                case
                    when m.status in ('manutencao', 'indisponivel', 'inativa') then m.status
                    when s.id is not null then 'ocupada'
                    else 'livre'
                end as status,
                s.id as sessao_atual_id,
                s.cliente_id as cliente_atual_id,
                s.cliente_id as cliente_id,
                s.iniciada_em as inicio_sessao_atual_em,
                s.iniciada_em as inicio,
                c.nome as cliente_atual_nome,
                c.nome as cliente_nome,
                m.criado_em,
                m.atualizado_em,
                m.deleted_at
            from maquinas m
            left join sessoes s
                on s.maquina_id = m.id
               and s.status = 'aberta'
               and s.deleted_at is null
            left join clientes c
                on c.id = s.cliente_id
            where m.deleted_at is null;

            pragma foreign_keys = on;
            """
        )

    def _migrate_simple_local_foreign_keys(self, conn: sqlite3.Connection) -> None:
        sessoes_fks = conn.execute("pragma foreign_key_list(sessoes)").fetchall()
        recargas_fks = conn.execute("pragma foreign_key_list(recargas)").fetchall()
        if not sessoes_fks and not recargas_fks:
            return

        conn.executescript(
            """
            pragma foreign_keys = off;
            drop view if exists vw_maquinas_estado_atual;

            alter table sessoes rename to sessoes_old_fk;
            create table sessoes (
                id text primary key,
                cliente_id text not null,
                maquina_id text not null,
                funcionario_abertura_id text,
                funcionario_encerramento_id text,
                status text not null default 'aberta',
                iniciada_em text not null,
                encerrada_em text,
                tempo_usado_min real,
                valor_cobrado real not null default 0,
                criado_em text not null,
                atualizado_em text not null,
                deleted_at text
            );
            insert into sessoes
            select * from sessoes_old_fk;
            drop table sessoes_old_fk;

            alter table recargas rename to recargas_old_fk;
            create table recargas (
                id text primary key,
                cliente_id text not null,
                funcionario_id text,
                tipo text not null,
                quantidade_horas real,
                valor_financeiro real,
                origem text not null default 'manual',
                descricao text,
                criado_em text not null,
                atualizado_em text not null,
                deleted_at text
            );
            insert into recargas
            select * from recargas_old_fk;
            drop table recargas_old_fk;

            create view if not exists vw_maquinas_estado_atual as
            select
                m.id as maquina_id,
                m.id as id,
                m.nome,
                m.tipo,
                m.status as status_operacional,
                case
                    when m.status in ('manutencao', 'indisponivel', 'inativa') then m.status
                    when s.id is not null then 'ocupada'
                    else 'livre'
                end as status,
                s.id as sessao_atual_id,
                s.cliente_id as cliente_atual_id,
                s.cliente_id as cliente_id,
                s.iniciada_em as inicio_sessao_atual_em,
                s.iniciada_em as inicio,
                c.nome as cliente_atual_nome,
                c.nome as cliente_nome,
                m.criado_em,
                m.atualizado_em,
                m.deleted_at
            from maquinas m
            left join sessoes s
                on s.maquina_id = m.id
               and s.status = 'aberta'
               and s.deleted_at is null
            left join clientes c
                on c.id = s.cliente_id
            where m.deleted_at is null;

            pragma foreign_keys = on;
            """
        )

    def _seed_maquinas(self, conn: sqlite3.Connection) -> None:
        count = conn.execute("select count(*) from maquinas where deleted_at is null").fetchone()[0]
        if count:
            return

        now = _now_iso()
        maquinas = [
            {"id": str(uuid.uuid4()), "nome": f"PC {i:02d}", "tipo": "PC", "status": "disponivel"}
            for i in range(1, 11)
        ]
        maquinas += [
            {"id": str(uuid.uuid4()), "nome": f"PS5 {i}", "tipo": "PS5", "status": "disponivel"}
            for i in range(1, 4)
        ]
        conn.executemany(
            """
            insert into maquinas (id, nome, tipo, status, criado_em, atualizado_em)
            values (:id, :nome, :tipo, :status, :criado_em, :atualizado_em)
            """,
            [{**maquina, "criado_em": now, "atualizado_em": now} for maquina in maquinas],
        )


class LocalSQLiteQuery:
    def __init__(self, client: LocalSQLiteClient, table_name: str):
        self.client = client
        self.table_name = table_name
        self._operation = "select"
        self._columns = "*"
        self._payload: dict[str, Any] | list[dict[str, Any]] | None = None
        self._filters: list[tuple[str, str, Any]] = []
        self._order: tuple[str, bool] | None = None
        self._limit: int | None = None
        self._single = False

    def select(self, columns: str = "*") -> "LocalSQLiteQuery":
        self._operation = "select"
        self._columns = columns or "*"
        return self

    def insert(self, payload: dict[str, Any] | list[dict[str, Any]]) -> "LocalSQLiteQuery":
        self._operation = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "LocalSQLiteQuery":
        self._operation = "update"
        self._payload = payload
        return self

    def eq(self, column: str, value: Any) -> "LocalSQLiteQuery":
        self._filters.append((column, "=", value))
        return self

    def is_(self, column: str, value: str) -> "LocalSQLiteQuery":
        self._filters.append((column, "is", None if str(value).lower() == "null" else value))
        return self

    def gte(self, column: str, value: Any) -> "LocalSQLiteQuery":
        self._filters.append((column, ">=", value))
        return self

    def lte(self, column: str, value: Any) -> "LocalSQLiteQuery":
        self._filters.append((column, "<=", value))
        return self

    def lt(self, column: str, value: Any) -> "LocalSQLiteQuery":
        self._filters.append((column, "<", value))
        return self

    def order(self, column: str, desc: bool = False) -> "LocalSQLiteQuery":
        self._order = (column, desc)
        return self

    def limit(self, value: int) -> "LocalSQLiteQuery":
        self._limit = value
        return self

    def single(self) -> "LocalSQLiteQuery":
        self._single = True
        self._limit = 1
        return self

    def execute(self) -> SimpleNamespace:
        if self._operation == "insert":
            return self._execute_insert()
        if self._operation == "update":
            return self._execute_update()
        return self._execute_select()

    def _where_sql(self) -> tuple[str, list[Any]]:
        if not self._filters:
            return "", []

        clauses = []
        params = []
        for column, op, value in self._filters:
            if op == "is":
                clauses.append(f"{column} is null" if value is None else f"{column} is ?")
                if value is not None:
                    params.append(value)
                continue
            clauses.append(f"{column} {op} ?")
            params.append(value)
        return " where " + " and ".join(clauses), params

    def _select_columns_sql(self) -> str:
        if self._columns.strip() == "*":
            return "*"
        columns = []
        for raw in self._columns.split(","):
            column = raw.strip()
            if not column:
                continue
            columns.append(column)
        return ", ".join(columns) if columns else "*"

    def _execute_select(self) -> SimpleNamespace:
        where_sql, params = self._where_sql()
        sql = f"select {self._select_columns_sql()} from {self.table_name}{where_sql}"
        if self._order:
            column, desc = self._order
            sql += f" order by {column} {'desc' if desc else 'asc'}"
        if self._limit is not None:
            sql += " limit ?"
            params.append(self._limit)

        with self.client.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        data = [_from_db_row(row) for row in rows]
        return SimpleNamespace(data=data[0] if self._single and data else data)

    def _execute_insert(self) -> SimpleNamespace:
        records = self._payload if isinstance(self._payload, list) else [self._payload]
        inserted: list[dict[str, Any]] = []
        now = _now_iso()

        with self.client.connect() as conn:
            for record in records:
                if record is None:
                    continue
                payload = dict(record)
                payload.setdefault("id", str(uuid.uuid4()))
                payload.setdefault("criado_em", now)
                payload.setdefault("atualizado_em", now)
                if self.table_name == "whatsapp_outbox":
                    payload.setdefault("enviar_apos", now)

                columns = list(payload.keys())
                placeholders = ", ".join("?" for _ in columns)
                sql = f"insert into {self.table_name} ({', '.join(columns)}) values ({placeholders})"
                conn.execute(sql, [_to_db_value(payload[column]) for column in columns])
                inserted_row = conn.execute(
                    f"select * from {self.table_name} where id = ?",
                    [payload["id"]],
                ).fetchone()
                inserted.append(_from_db_row(inserted_row) or payload)
            conn.commit()

        return SimpleNamespace(data=inserted)

    def _execute_update(self) -> SimpleNamespace:
        if not isinstance(self._payload, dict):
            raise ValueError("Payload de update invalido.")

        payload = dict(self._payload)
        payload["atualizado_em"] = _now_iso()
        where_sql, params = self._where_sql()
        if not where_sql:
            raise ValueError("Update sem filtro bloqueado.")

        set_sql = ", ".join(f"{column} = ?" for column in payload.keys())
        values = [_to_db_value(value) for value in payload.values()]
        sql = f"update {self.table_name} set {set_sql}{where_sql}"

        with self.client.connect() as conn:
            conn.execute(sql, values + params)
            rows = conn.execute(f"select * from {self.table_name}{where_sql}", params).fetchall()
            conn.commit()

        return SimpleNamespace(data=[_from_db_row(row) for row in rows])
