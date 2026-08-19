begin;

set search_path = public, extensions;

lock table
    public.clientes,
    public.funcionarios,
    public.maquinas,
    public.sessoes,
    public.recargas,
    public.movimentacoes,
    public.whatsapp_canais,
    public.whatsapp_contatos,
    public.whatsapp_conversas,
    public.whatsapp_mensagens,
    public.whatsapp_outbox,
    public.whatsapp_webhook_events
in access exclusive mode;

drop view if exists public.vw_maquinas_painel;
drop view if exists public.vw_maquinas_estado_atual;

update public.clientes
set
    nome = btrim(nome),
    telefone = public.normalize_phone_br(telefone),
    email = nullif(lower(btrim(email)), '');

alter table public.clientes
    alter column saldo_horas type numeric(8,2) using round(coalesce(saldo_horas, 0)::numeric, 2),
    alter column saldo_horas set default 0.00,
    alter column saldo_horas set not null,
    alter column saldo_dinheiro type numeric(12,2) using round(coalesce(saldo_dinheiro, 0)::numeric, 2),
    alter column saldo_dinheiro set default 0.00,
    alter column saldo_dinheiro set not null,
    alter column criado_em set default timezone('utc', now()),
    alter column email type citext using nullif(lower(btrim(email::text)), '')::citext;

alter table public.clientes
    add column if not exists atualizado_em timestamptz,
    add column if not exists deleted_at timestamptz;

update public.clientes
set atualizado_em = coalesce(atualizado_em, criado_em, timezone('utc', now()));

alter table public.clientes
    alter column atualizado_em set default timezone('utc', now()),
    alter column atualizado_em set not null;

drop index if exists public.clientes_telefone_unique_idx;
drop index if exists public.clientes_email_unique_idx;

create unique index clientes_telefone_unique_idx
    on public.clientes (telefone)
    where telefone is not null and deleted_at is null;

create unique index clientes_email_unique_idx
    on public.clientes (email)
    where email is not null and deleted_at is null;

create index if not exists clientes_nome_idx
    on public.clientes (nome)
    where deleted_at is null;

create index if not exists clientes_whatsapp_ultimo_contato_em_idx
    on public.clientes (whatsapp_ultimo_contato_em desc);

alter table public.clientes
    drop constraint if exists clientes_nome_nao_vazio_chk,
    drop constraint if exists clientes_telefone_formato_chk,
    drop constraint if exists clientes_email_formato_chk,
    drop constraint if exists clientes_saldo_horas_nao_negativo_chk,
    drop constraint if exists clientes_saldo_dinheiro_nao_negativo_chk;

alter table public.clientes
    add constraint clientes_nome_nao_vazio_chk check (length(btrim(nome)) >= 3),
    add constraint clientes_telefone_formato_chk check (telefone is null or telefone ~ '^[0-9]{12,13}$'),
    add constraint clientes_email_formato_chk check (email is null or email::text ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    add constraint clientes_saldo_horas_nao_negativo_chk check (saldo_horas >= 0),
    add constraint clientes_saldo_dinheiro_nao_negativo_chk check (saldo_dinheiro >= 0);

drop trigger if exists trg_clientes_set_atualizado_em on public.clientes;
create trigger trg_clientes_set_atualizado_em
before update on public.clientes
for each row
execute function public.set_atualizado_em();

alter table public.funcionarios
    drop constraint if exists funcionarios_usuario_key;

alter table public.funcionarios
    add column if not exists senha_hash bytea,
    add column if not exists senha_algoritmo text,
    add column if not exists ultimo_login_em timestamptz,
    add column if not exists atualizado_em timestamptz,
    add column if not exists deleted_at timestamptz;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'funcionarios'
          and column_name = 'senha'
    ) then
        execute $sql$
            update public.funcionarios
            set
                senha_hash = coalesce(
                    senha_hash,
                    case
                        when senha is null or btrim(senha) = '' then null
                        when senha like '$2a$%' or senha like '$2b$%' or senha like '$2y$%' then convert_to(senha, 'UTF8')
                        else convert_to(crypt(senha, gen_salt('bf')), 'UTF8')
                    end
                ),
                senha_algoritmo = coalesce(
                    nullif(btrim(senha_algoritmo), ''),
                    case
                        when senha is null or btrim(senha) = '' then null
                        when senha like '$2a$%' or senha like '$2b$%' or senha like '$2y$%' then 'bcrypt'
                        else 'pgcrypto_crypt'
                    end
                )
            where senha_hash is null
               or coalesce(nullif(btrim(senha_algoritmo), ''), '') = ''
        $sql$;
    end if;
end $$;

update public.funcionarios
set
    usuario = btrim(usuario),
    nome = btrim(nome),
    cargo = case
        when lower(btrim(coalesce(cargo, ''))) in ('admin', 'gerente', 'atendente', 'operador')
            then lower(btrim(cargo))
        else 'admin'
    end,
    senha_algoritmo = case
        when senha_hash is not null and coalesce(nullif(btrim(senha_algoritmo), ''), '') = '' then 'bcrypt'
        else senha_algoritmo
    end,
    atualizado_em = coalesce(atualizado_em, criado_em, timezone('utc', now()));

alter table public.funcionarios
    drop column if exists senha,
    alter column usuario type citext using btrim(usuario)::citext,
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now()),
    alter column atualizado_em set not null,
    alter column senha_hash set not null,
    alter column senha_algoritmo set default 'bcrypt',
    alter column senha_algoritmo set not null;

drop index if exists public.funcionarios_usuario_unique_idx;

create unique index funcionarios_usuario_unique_idx
    on public.funcionarios (usuario)
    where deleted_at is null;

create index if not exists funcionarios_cargo_idx
    on public.funcionarios (cargo)
    where deleted_at is null;

alter table public.funcionarios
    drop constraint if exists funcionarios_usuario_nao_vazio_chk,
    drop constraint if exists funcionarios_nome_nao_vazio_chk,
    drop constraint if exists funcionarios_senha_hash_nao_vazia_chk,
    drop constraint if exists funcionarios_senha_algoritmo_chk,
    drop constraint if exists funcionarios_cargo_chk;

alter table public.funcionarios
    add constraint funcionarios_usuario_nao_vazio_chk check (length(btrim(usuario::text)) >= 3),
    add constraint funcionarios_nome_nao_vazio_chk check (length(btrim(nome)) >= 3),
    add constraint funcionarios_senha_hash_nao_vazia_chk check (octet_length(senha_hash) > 0),
    add constraint funcionarios_senha_algoritmo_chk check (senha_algoritmo in ('bcrypt', 'pgcrypto_crypt')),
    add constraint funcionarios_cargo_chk check (cargo in ('admin', 'gerente', 'atendente', 'operador'));

drop trigger if exists trg_funcionarios_set_atualizado_em on public.funcionarios;
create trigger trg_funcionarios_set_atualizado_em
before update on public.funcionarios
for each row
execute function public.set_atualizado_em();

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'maquinas'
          and column_name = 'cliente_id'
    ) and exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'maquinas'
          and column_name = 'inicio'
    ) and exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'inicio'
    ) and exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'fim'
    ) then
        execute $sql$
            insert into public.sessoes (
                cliente_id,
                maquina_id,
                inicio,
                fim,
                tempo_usado_min,
                valor_cobrado,
                criado_em
            )
            select
                m.cliente_id,
                m.id,
                m.inicio,
                null,
                null,
                0,
                coalesce(m.inicio, m.criado_em)
            from public.maquinas m
            where lower(coalesce(m.status, '')) = 'ocupada'
              and m.cliente_id is not null
              and m.inicio is not null
              and not exists (
                    select 1
                    from public.sessoes s
                    where s.maquina_id = m.id
                      and s.fim is null
                )
        $sql$;
    end if;
end $$;

alter table public.maquinas
    add column if not exists observacoes text,
    add column if not exists atualizado_em timestamptz,
    add column if not exists deleted_at timestamptz;

update public.maquinas
set
    nome = btrim(nome),
    tipo = btrim(tipo),
    status = case
        when lower(coalesce(status, '')) in ('manutencao', 'indisponivel', 'inativa') then lower(status)
        else 'disponivel'
    end;

alter table public.maquinas
    alter column atualizado_em set default timezone('utc', now());

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'maquinas'
          and column_name = 'criado_em'
          and data_type = 'timestamp without time zone'
    ) then
        alter table public.maquinas
            alter column criado_em type timestamptz
            using public.legacy_ts_to_utc(criado_em);
    end if;
end $$;

update public.maquinas
set atualizado_em = coalesce(atualizado_em, criado_em, timezone('utc', now()));

alter table public.maquinas
    drop column if exists cliente_id,
    drop column if exists inicio,
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now()),
    alter column atualizado_em set not null,
    alter column status set default 'disponivel',
    alter column status set not null;

drop index if exists public.maquinas_nome_unique_idx;

create unique index maquinas_nome_unique_idx
    on public.maquinas (lower(nome))
    where deleted_at is null;

create index if not exists maquinas_status_idx
    on public.maquinas (status)
    where deleted_at is null;

alter table public.maquinas
    drop constraint if exists maquinas_nome_nao_vazio_chk,
    drop constraint if exists maquinas_tipo_nao_vazio_chk,
    drop constraint if exists maquinas_status_chk;

alter table public.maquinas
    add constraint maquinas_nome_nao_vazio_chk check (length(btrim(nome)) >= 1),
    add constraint maquinas_tipo_nao_vazio_chk check (length(btrim(tipo)) >= 1),
    add constraint maquinas_status_chk check (status in ('disponivel', 'manutencao', 'indisponivel', 'inativa'));

drop trigger if exists trg_maquinas_set_atualizado_em on public.maquinas;
create trigger trg_maquinas_set_atualizado_em
before update on public.maquinas
for each row
execute function public.set_atualizado_em();

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'inicio'
    ) and not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'iniciada_em'
    ) then
        alter table public.sessoes
            rename column inicio to iniciada_em;
    end if;
end $$;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'fim'
    ) and not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'encerrada_em'
    ) then
        alter table public.sessoes
            rename column fim to encerrada_em;
    end if;
end $$;

alter table public.sessoes
    add column if not exists funcionario_abertura_id uuid,
    add column if not exists funcionario_encerramento_id uuid,
    add column if not exists status text,
    add column if not exists observacoes text,
    add column if not exists atualizado_em timestamptz;

alter table public.sessoes
    alter column tempo_usado_min type numeric(10,2) using case when tempo_usado_min is null then null else round(tempo_usado_min::numeric, 2) end,
    alter column valor_cobrado type numeric(12,2) using round(coalesce(valor_cobrado, 0)::numeric, 2);

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'iniciada_em'
          and data_type = 'timestamp without time zone'
    ) then
        alter table public.sessoes
            alter column iniciada_em type timestamptz
            using public.legacy_ts_to_utc(iniciada_em);
    end if;
end $$;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'encerrada_em'
          and data_type = 'timestamp without time zone'
    ) then
        alter table public.sessoes
            alter column encerrada_em type timestamptz
            using public.legacy_ts_to_utc(encerrada_em);
    end if;
end $$;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'criado_em'
          and data_type = 'timestamp without time zone'
    ) then
        alter table public.sessoes
            alter column criado_em type timestamptz
            using public.legacy_ts_to_utc(criado_em);
    end if;
end $$;

update public.sessoes
set
    status = case
        when lower(btrim(coalesce(status, ''))) = 'cancelada' then 'cancelada'
        when encerrada_em is null then 'aberta'
        else 'encerrada'
    end,
    atualizado_em = coalesce(atualizado_em, encerrada_em, iniciada_em, criado_em, timezone('utc', now()));

alter table public.sessoes
    alter column cliente_id set not null,
    alter column maquina_id set not null,
    alter column iniciada_em set default timezone('utc', now()),
    alter column iniciada_em set not null,
    alter column criado_em set default timezone('utc', now()),
    alter column criado_em set not null,
    alter column atualizado_em set default timezone('utc', now()),
    alter column atualizado_em set not null,
    alter column valor_cobrado set default 0.00,
    alter column valor_cobrado set not null,
    alter column status set default 'aberta',
    alter column status set not null;

alter table public.sessoes
    drop constraint if exists sessoes_cliente_id_fkey,
    drop constraint if exists sessoes_maquina_id_fkey,
    drop constraint if exists sessoes_funcionario_abertura_id_fkey,
    drop constraint if exists sessoes_funcionario_encerramento_id_fkey,
    drop constraint if exists sessoes_status_chk,
    drop constraint if exists sessoes_tempo_usado_min_chk,
    drop constraint if exists sessoes_valor_cobrado_chk,
    drop constraint if exists sessoes_datas_chk,
    drop constraint if exists sessoes_status_datas_chk;

alter table public.sessoes
    add constraint sessoes_cliente_id_fkey foreign key (cliente_id) references public.clientes(id) on delete restrict,
    add constraint sessoes_maquina_id_fkey foreign key (maquina_id) references public.maquinas(id) on delete restrict,
    add constraint sessoes_funcionario_abertura_id_fkey foreign key (funcionario_abertura_id) references public.funcionarios(id) on delete set null,
    add constraint sessoes_funcionario_encerramento_id_fkey foreign key (funcionario_encerramento_id) references public.funcionarios(id) on delete set null,
    add constraint sessoes_status_chk check (status in ('aberta', 'encerrada', 'cancelada')),
    add constraint sessoes_tempo_usado_min_chk check (tempo_usado_min is null or tempo_usado_min >= 0),
    add constraint sessoes_valor_cobrado_chk check (valor_cobrado >= 0),
    add constraint sessoes_datas_chk check (encerrada_em is null or encerrada_em >= iniciada_em),
    add constraint sessoes_status_datas_chk check (
        (status = 'aberta' and encerrada_em is null)
        or (status in ('encerrada', 'cancelada') and encerrada_em is not null)
    );

drop index if exists public.sessoes_maquina_aberta_unique_idx;

create unique index sessoes_maquina_aberta_unique_idx
    on public.sessoes (maquina_id)
    where status = 'aberta';

create index if not exists sessoes_cliente_id_iniciada_em_idx
    on public.sessoes (cliente_id, iniciada_em desc);

create index if not exists sessoes_maquina_id_iniciada_em_idx
    on public.sessoes (maquina_id, iniciada_em desc);

create index if not exists sessoes_status_iniciada_em_idx
    on public.sessoes (status, iniciada_em desc);

drop trigger if exists trg_sessoes_set_atualizado_em on public.sessoes;
create trigger trg_sessoes_set_atualizado_em
before update on public.sessoes
for each row
execute function public.set_atualizado_em();

alter table public.recargas
    add column if not exists funcionario_id uuid,
    add column if not exists quantidade_horas numeric(8,2),
    add column if not exists valor_financeiro numeric(12,2),
    add column if not exists origem text,
    add column if not exists descricao text,
    add column if not exists atualizado_em timestamptz;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'recargas'
          and column_name = 'valor'
    ) then
        execute $sql$
            update public.recargas
            set
                quantidade_horas = case
                    when lower(btrim(coalesce(tipo, ''))) in ('horas', 'horas_por_saldo') then round(valor::numeric, 2)
                    else quantidade_horas
                end,
                valor_financeiro = case
                    when lower(btrim(coalesce(tipo, ''))) = 'dinheiro' then round(valor::numeric, 2)
                    when lower(btrim(coalesce(tipo, ''))) = 'horas_por_saldo' then round((valor::numeric * 10.00), 2)
                    else valor_financeiro
                end
            where valor is not null
        $sql$;
    end if;
end $$;

update public.recargas
set
    tipo = case
        when lower(btrim(coalesce(tipo, ''))) in ('horas', 'dinheiro', 'horas_por_saldo', 'ajuste')
            then lower(btrim(tipo))
        else 'ajuste'
    end,
    origem = case
        when lower(btrim(coalesce(origem, ''))) in ('manual', 'whatsapp', 'sistema', 'campanha', 'ajuste')
            then lower(btrim(origem))
        else 'manual'
    end,
    descricao = case
        when lower(btrim(coalesce(tipo, ''))) = 'horas_por_saldo'
             and coalesce(nullif(btrim(descricao), ''), '') = ''
            then 'Migrado do legado assumindo preco_hora = 10.00.'
        else descricao
    end,
    atualizado_em = coalesce(atualizado_em, criado_em, timezone('utc', now()));

alter table public.recargas
    drop column if exists valor,
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now()),
    alter column atualizado_em set not null,
    alter column origem set default 'manual',
    alter column origem set not null,
    alter column tipo set not null;

alter table public.recargas
    drop constraint if exists recargas_funcionario_id_fkey,
    drop constraint if exists recargas_tipo_chk,
    drop constraint if exists recargas_origem_chk,
    drop constraint if exists recargas_tipo_valores_chk;

alter table public.recargas
    add constraint recargas_funcionario_id_fkey foreign key (funcionario_id) references public.funcionarios(id) on delete set null,
    add constraint recargas_tipo_chk check (tipo in ('horas', 'dinheiro', 'horas_por_saldo', 'ajuste')),
    add constraint recargas_origem_chk check (origem in ('manual', 'whatsapp', 'sistema', 'campanha', 'ajuste')),
    add constraint recargas_tipo_valores_chk check (
        (tipo = 'dinheiro' and quantidade_horas is null and valor_financeiro is not null and valor_financeiro > 0)
        or (tipo = 'horas' and quantidade_horas is not null and quantidade_horas > 0 and coalesce(valor_financeiro, 0) >= 0)
        or (tipo = 'horas_por_saldo' and quantidade_horas is not null and quantidade_horas > 0 and valor_financeiro is not null and valor_financeiro > 0)
        or (tipo = 'ajuste' and (coalesce(quantidade_horas, 0) <> 0 or coalesce(valor_financeiro, 0) <> 0))
    );

create index if not exists recargas_cliente_id_criado_em_idx
    on public.recargas (cliente_id, criado_em desc);

create index if not exists recargas_funcionario_id_idx
    on public.recargas (funcionario_id);

create index if not exists recargas_tipo_criado_em_idx
    on public.recargas (tipo, criado_em desc);

drop trigger if exists trg_recargas_set_atualizado_em on public.recargas;
create trigger trg_recargas_set_atualizado_em
before update on public.recargas
for each row
execute function public.set_atualizado_em();

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'movimentacoes'
          and column_name = 'funcionario'
    ) and not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'movimentacoes'
          and column_name = 'funcionario_legacy'
    ) then
        alter table public.movimentacoes
            rename column funcionario to funcionario_legacy;
    end if;
end $$;

alter table public.movimentacoes
    add column if not exists cliente_id uuid,
    add column if not exists funcionario_id uuid,
    add column if not exists recarga_id uuid,
    add column if not exists sessao_id uuid,
    add column if not exists metadata jsonb not null default '{}'::jsonb,
    add column if not exists atualizado_em timestamptz;

alter table public.movimentacoes
    alter column valor type numeric(12,2) using round(coalesce(valor, 0)::numeric, 2);

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'movimentacoes'
          and column_name = 'funcionario_legacy'
    ) then
        execute $sql$
            update public.movimentacoes m
            set
                metadata = jsonb_strip_nulls(
                    coalesce(m.metadata, '{}'::jsonb)
                    || jsonb_build_object(
                        'legacy_funcionario', nullif(btrim(m.funcionario_legacy), ''),
                        'legacy_tipo', m.tipo,
                        'legacy_categoria', m.categoria
                    )
                ),
                tipo = case
                    when lower(btrim(coalesce(m.tipo, ''))) in ('entrada', 'saida', 'ajuste') then lower(btrim(m.tipo))
                    else 'ajuste'
                end,
                categoria = case
                    when lower(btrim(coalesce(m.categoria, ''))) in ('recarga', 'sessao', 'produto', 'despesa', 'estorno', 'sangria', 'suprimento', 'ajuste') then lower(btrim(m.categoria))
                    when lower(btrim(coalesce(m.categoria, ''))) in ('recargas') then 'recarga'
                    when lower(btrim(coalesce(m.categoria, ''))) in ('sessoes') then 'sessao'
                    else 'ajuste'
                end,
                funcionario_id = coalesce(
                    m.funcionario_id,
                    (
                        select f.id
                        from public.funcionarios f
                        where lower(f.usuario::text) = lower(btrim(m.funcionario_legacy))
                        limit 1
                    ),
                    (
                        select f.id
                        from public.funcionarios f
                        where lower(f.nome) = lower(btrim(m.funcionario_legacy))
                        limit 1
                    )
                ),
                atualizado_em = coalesce(m.atualizado_em, m.criado_em, timezone('utc', now()))
        $sql$;
    else
        update public.movimentacoes m
        set
            metadata = jsonb_strip_nulls(
                coalesce(m.metadata, '{}'::jsonb)
                || jsonb_build_object(
                    'legacy_tipo', m.tipo,
                    'legacy_categoria', m.categoria
                )
            ),
            tipo = case
                when lower(btrim(coalesce(m.tipo, ''))) in ('entrada', 'saida', 'ajuste') then lower(btrim(m.tipo))
                else 'ajuste'
            end,
            categoria = case
                when lower(btrim(coalesce(m.categoria, ''))) in ('recarga', 'sessao', 'produto', 'despesa', 'estorno', 'sangria', 'suprimento', 'ajuste') then lower(btrim(m.categoria))
                when lower(btrim(coalesce(m.categoria, ''))) in ('recargas') then 'recarga'
                when lower(btrim(coalesce(m.categoria, ''))) in ('sessoes') then 'sessao'
                else 'ajuste'
            end,
            atualizado_em = coalesce(m.atualizado_em, m.criado_em, timezone('utc', now()));
    end if;
end $$;

alter table public.movimentacoes
    drop column if exists funcionario_legacy,
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now()),
    alter column atualizado_em set not null,
    alter column valor set not null;

alter table public.movimentacoes
    drop constraint if exists movimentacoes_cliente_id_fkey,
    drop constraint if exists movimentacoes_funcionario_id_fkey,
    drop constraint if exists movimentacoes_recarga_id_fkey,
    drop constraint if exists movimentacoes_sessao_id_fkey,
    drop constraint if exists movimentacoes_tipo_chk,
    drop constraint if exists movimentacoes_categoria_chk,
    drop constraint if exists movimentacoes_valor_chk;

alter table public.movimentacoes
    add constraint movimentacoes_cliente_id_fkey foreign key (cliente_id) references public.clientes(id) on delete set null,
    add constraint movimentacoes_funcionario_id_fkey foreign key (funcionario_id) references public.funcionarios(id) on delete set null,
    add constraint movimentacoes_recarga_id_fkey foreign key (recarga_id) references public.recargas(id) on delete set null,
    add constraint movimentacoes_sessao_id_fkey foreign key (sessao_id) references public.sessoes(id) on delete set null,
    add constraint movimentacoes_tipo_chk check (tipo in ('entrada', 'saida', 'ajuste')),
    add constraint movimentacoes_categoria_chk check (categoria in ('recarga', 'sessao', 'produto', 'despesa', 'estorno', 'sangria', 'suprimento', 'ajuste')),
    add constraint movimentacoes_valor_chk check (valor >= 0);

create index if not exists movimentacoes_criado_em_idx
    on public.movimentacoes (criado_em desc);

create index if not exists movimentacoes_tipo_categoria_criado_em_idx
    on public.movimentacoes (tipo, categoria, criado_em desc);

create index if not exists movimentacoes_cliente_id_idx
    on public.movimentacoes (cliente_id);

create index if not exists movimentacoes_funcionario_id_idx
    on public.movimentacoes (funcionario_id);

create index if not exists movimentacoes_recarga_id_idx
    on public.movimentacoes (recarga_id);

create index if not exists movimentacoes_sessao_id_idx
    on public.movimentacoes (sessao_id);

drop trigger if exists trg_movimentacoes_set_atualizado_em on public.movimentacoes;
create trigger trg_movimentacoes_set_atualizado_em
before update on public.movimentacoes
for each row
execute function public.set_atualizado_em();

alter table public.whatsapp_canais
    add column if not exists configuracao jsonb not null default '{}'::jsonb,
    add column if not exists deleted_at timestamptz;

update public.whatsapp_canais
set
    nome = btrim(nome),
    provider = case
        when lower(btrim(coalesce(provider, ''))) in ('meta_cloud_api', 'twilio', '360dialog', 'evolution', 'outro') then lower(btrim(provider))
        else 'meta_cloud_api'
    end,
    status = case
        when lower(btrim(coalesce(status, ''))) in ('rascunho', 'ativo', 'inativo', 'sandbox') then lower(btrim(status))
        else 'rascunho'
    end,
    phone_number_id = nullif(btrim(phone_number_id), '');

alter table public.whatsapp_canais
    alter column nome type citext using btrim(nome)::citext,
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now());

drop index if exists public.whatsapp_canais_nome_unique_idx;
drop index if exists public.whatsapp_canais_phone_number_id_unique_idx;

create unique index whatsapp_canais_nome_unique_idx
    on public.whatsapp_canais (nome)
    where deleted_at is null;

create unique index whatsapp_canais_phone_number_id_unique_idx
    on public.whatsapp_canais (phone_number_id)
    where phone_number_id is not null and deleted_at is null;

create index if not exists whatsapp_canais_status_idx
    on public.whatsapp_canais (status)
    where deleted_at is null;

drop trigger if exists trg_whatsapp_canais_touch_atualizado_em on public.whatsapp_canais;
drop trigger if exists trg_whatsapp_canais_set_atualizado_em on public.whatsapp_canais;
create trigger trg_whatsapp_canais_set_atualizado_em
before update on public.whatsapp_canais
for each row
execute function public.set_atualizado_em();

insert into public.whatsapp_canais (
    nome,
    provider,
    status,
    criado_em,
    atualizado_em
)
select
    'Canal legado sem vinculo',
    'meta_cloud_api',
    'sandbox',
    timezone('utc', now()),
    timezone('utc', now())
where not exists (
    select 1
    from public.whatsapp_canais
    where lower(nome::text) = 'canal legado sem vinculo'
);

alter table public.whatsapp_contatos
    add column if not exists observacoes text,
    add column if not exists deleted_at timestamptz;

update public.whatsapp_contatos
set
    canal_id = coalesce(
        canal_id,
        (
            select id
            from public.whatsapp_canais
            where lower(nome::text) = 'canal legado sem vinculo'
            order by criado_em
            limit 1
        )
    ),
    telefone_normalizado = coalesce(
        public.normalize_phone_br(telefone_normalizado),
        public.normalize_phone_br(telefone)
    ),
    telefone = coalesce(nullif(btrim(telefone), ''), public.normalize_phone_br(telefone)),
    origem = case
        when lower(btrim(coalesce(origem, ''))) in ('whatsapp', 'manual', 'importacao') then lower(btrim(origem))
        else 'whatsapp'
    end,
    status = case
        when lower(btrim(coalesce(status, ''))) in ('lead', 'cliente', 'bloqueado', 'arquivado') then lower(btrim(status))
        else 'lead'
    end;

alter table public.whatsapp_contatos
    alter column canal_id set not null,
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now());

drop index if exists public.whatsapp_contatos_telefone_unique_idx;
drop index if exists public.whatsapp_contatos_wa_id_unique_idx;
drop index if exists public.whatsapp_contatos_canal_telefone_unique_idx;
drop index if exists public.whatsapp_contatos_canal_wa_id_unique_idx;

create unique index whatsapp_contatos_canal_telefone_unique_idx
    on public.whatsapp_contatos (canal_id, telefone_normalizado)
    where deleted_at is null;

create unique index whatsapp_contatos_canal_wa_id_unique_idx
    on public.whatsapp_contatos (canal_id, wa_id)
    where wa_id is not null and deleted_at is null;

create index if not exists whatsapp_contatos_cliente_id_idx
    on public.whatsapp_contatos (cliente_id);

create index if not exists whatsapp_contatos_ultima_mensagem_em_idx
    on public.whatsapp_contatos (ultima_mensagem_em desc);

drop trigger if exists trg_whatsapp_contatos_touch_atualizado_em on public.whatsapp_contatos;
drop trigger if exists trg_whatsapp_contatos_set_atualizado_em on public.whatsapp_contatos;
create trigger trg_whatsapp_contatos_set_atualizado_em
before update on public.whatsapp_contatos
for each row
execute function public.set_atualizado_em();

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'whatsapp_conversas_id_contato_unique'
          and conrelid = 'public.whatsapp_conversas'::regclass
    ) then
        alter table public.whatsapp_conversas
            add constraint whatsapp_conversas_id_contato_unique unique (id, contato_id);
    end if;
end $$;

update public.whatsapp_conversas wc
set
    cliente_id = coalesce(wc.cliente_id, ct.cliente_id),
    status = case
        when lower(btrim(coalesce(wc.status, ''))) in ('aberta', 'pendente', 'encerrada', 'bot') then lower(btrim(wc.status))
        else 'aberta'
    end,
    origem = case
        when lower(btrim(coalesce(wc.origem, ''))) in ('inbound', 'outbound', 'manual') then lower(btrim(wc.origem))
        else 'inbound'
    end,
    prioridade = case
        when lower(btrim(coalesce(wc.prioridade, ''))) in ('baixa', 'normal', 'alta') then lower(btrim(wc.prioridade))
        else 'normal'
    end
from public.whatsapp_contatos ct
where ct.id = wc.contato_id;

drop index if exists public.whatsapp_conversas_uma_aberta_por_contato_idx;
drop index if exists public.whatsapp_conversas_aberta_por_contato_unique_idx;

create unique index whatsapp_conversas_aberta_por_contato_unique_idx
    on public.whatsapp_conversas (contato_id)
    where encerrada_em is null and status <> 'encerrada';

create index if not exists whatsapp_conversas_status_ultima_mensagem_em_idx
    on public.whatsapp_conversas (status, ultima_mensagem_em desc);

create index if not exists whatsapp_conversas_funcionario_status_idx
    on public.whatsapp_conversas (funcionario_responsavel_id, status);

create index if not exists whatsapp_conversas_cliente_aberta_em_idx
    on public.whatsapp_conversas (cliente_id, aberta_em desc);

drop trigger if exists trg_whatsapp_conversas_touch_atualizado_em on public.whatsapp_conversas;
drop trigger if exists trg_whatsapp_conversas_set_atualizado_em on public.whatsapp_conversas;
create trigger trg_whatsapp_conversas_set_atualizado_em
before update on public.whatsapp_conversas
for each row
execute function public.set_atualizado_em();

alter table public.whatsapp_mensagens
    drop constraint if exists whatsapp_mensagens_conversa_id_fkey,
    drop constraint if exists whatsapp_mensagens_contato_id_fkey,
    drop constraint if exists whatsapp_mensagens_cliente_id_fkey;

update public.whatsapp_mensagens wm
set contato_id = wc.contato_id
from public.whatsapp_conversas wc
where wc.id = wm.conversa_id
  and wm.contato_id is distinct from wc.contato_id;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'whatsapp_mensagens'
          and column_name = 'cliente_id'
    ) then
        execute $sql$
            update public.whatsapp_mensagens
            set payload = coalesce(payload, '{}'::jsonb) || jsonb_build_object('legacy_cliente_id', cliente_id::text)
            where cliente_id is not null
        $sql$;
    end if;
end $$;

update public.whatsapp_mensagens
set
    direcao = case
        when lower(btrim(coalesce(direcao, ''))) in ('entrada', 'saida') then lower(btrim(direcao))
        else 'entrada'
    end,
    tipo = case
        when lower(btrim(coalesce(tipo, ''))) in ('texto', 'imagem', 'audio', 'video', 'documento', 'sticker', 'template', 'interativo', 'sistema') then lower(btrim(tipo))
        else 'sistema'
    end,
    status = case
        when lower(btrim(coalesce(status, ''))) in ('fila', 'recebida', 'enviada', 'entregue', 'lida', 'falhou', 'ignorada') then lower(btrim(status))
        else 'recebida'
    end,
    provider_message_id = nullif(btrim(provider_message_id), '');

alter table public.whatsapp_mensagens
    drop column if exists cliente_id;

alter table public.whatsapp_mensagens
    drop constraint if exists whatsapp_mensagens_conversa_contato_fkey;

alter table public.whatsapp_mensagens
    add constraint whatsapp_mensagens_conversa_contato_fkey
        foreign key (conversa_id, contato_id) references public.whatsapp_conversas(id, contato_id) on delete restrict;

drop index if exists public.whatsapp_mensagens_conversa_idx;
drop index if exists public.whatsapp_mensagens_contato_idx;
drop index if exists public.whatsapp_mensagens_status_idx;

create index if not exists whatsapp_mensagens_conversa_criado_em_idx
    on public.whatsapp_mensagens (conversa_id, criado_em desc);

create index if not exists whatsapp_mensagens_contato_criado_em_idx
    on public.whatsapp_mensagens (contato_id, criado_em desc);

create index if not exists whatsapp_mensagens_status_criado_em_idx
    on public.whatsapp_mensagens (status, criado_em desc);

drop trigger if exists trg_whatsapp_mensagens_touch_atualizado_em on public.whatsapp_mensagens;
drop trigger if exists trg_whatsapp_mensagens_set_atualizado_em on public.whatsapp_mensagens;
create trigger trg_whatsapp_mensagens_set_atualizado_em
before update on public.whatsapp_mensagens
for each row
execute function public.set_atualizado_em();

alter table public.whatsapp_outbox
    drop constraint if exists whatsapp_outbox_conversa_id_fkey,
    drop constraint if exists whatsapp_outbox_contato_id_fkey,
    drop constraint if exists whatsapp_outbox_cliente_id_fkey;

alter table public.whatsapp_outbox
    add column if not exists mensagem_id uuid,
    add column if not exists midia_url text,
    add column if not exists idempotency_key text,
    add column if not exists provider_message_id text;

update public.whatsapp_outbox wo
set contato_id = wc.contato_id
from public.whatsapp_conversas wc
where wc.id = wo.conversa_id
  and wo.conversa_id is not null
  and wo.contato_id is distinct from wc.contato_id;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'whatsapp_outbox'
          and column_name = 'cliente_id'
    ) then
        execute $sql$
            update public.whatsapp_outbox
            set payload = coalesce(payload, '{}'::jsonb) || jsonb_build_object('legacy_cliente_id', cliente_id::text)
            where cliente_id is not null
        $sql$;
    end if;
end $$;

update public.whatsapp_outbox
set
    tipo = case
        when lower(btrim(coalesce(tipo, ''))) in ('texto', 'template', 'imagem', 'documento') then lower(btrim(tipo))
        else 'texto'
    end,
    status = case
        when lower(btrim(coalesce(status, ''))) in ('pendente', 'processando', 'enviada', 'falhou', 'cancelada') then lower(btrim(status))
        else 'pendente'
    end,
    destino = btrim(destino),
    destino_normalizado = public.normalize_phone_br(coalesce(destino_normalizado, destino)),
    midia_url = coalesce(midia_url, payload ->> 'midia_url', payload ->> 'media_id');

alter table public.whatsapp_outbox
    drop column if exists cliente_id;

alter table public.whatsapp_outbox
    drop constraint if exists whatsapp_outbox_conversa_contato_fkey,
    drop constraint if exists whatsapp_outbox_mensagem_id_fkey;

alter table public.whatsapp_outbox
    add constraint whatsapp_outbox_contato_id_fkey
        foreign key (contato_id) references public.whatsapp_contatos(id) on delete restrict,
    add constraint whatsapp_outbox_conversa_contato_fkey
        foreign key (conversa_id, contato_id) references public.whatsapp_conversas(id, contato_id) on delete restrict,
    add constraint whatsapp_outbox_mensagem_id_fkey
        foreign key (mensagem_id) references public.whatsapp_mensagens(id) on delete set null;

drop index if exists public.whatsapp_outbox_status_idx;
drop index if exists public.whatsapp_outbox_contato_idx;

create index if not exists whatsapp_outbox_fila_idx
    on public.whatsapp_outbox (status, enviar_apos)
    where status in ('pendente', 'processando');

create index if not exists whatsapp_outbox_contato_criado_em_idx
    on public.whatsapp_outbox (contato_id, criado_em desc);

create index if not exists whatsapp_outbox_conversa_criado_em_idx
    on public.whatsapp_outbox (conversa_id, criado_em desc);

drop trigger if exists trg_whatsapp_outbox_touch_atualizado_em on public.whatsapp_outbox;
drop trigger if exists trg_whatsapp_outbox_set_atualizado_em on public.whatsapp_outbox;
create trigger trg_whatsapp_outbox_set_atualizado_em
before update on public.whatsapp_outbox
for each row
execute function public.set_atualizado_em();

alter table public.whatsapp_webhook_events
    add column if not exists headers jsonb not null default '{}'::jsonb,
    add column if not exists atualizado_em timestamptz;

update public.whatsapp_webhook_events
set atualizado_em = coalesce(atualizado_em, processado_em, recebido_em, timezone('utc', now()));

alter table public.whatsapp_webhook_events
    alter column recebido_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now()),
    alter column atualizado_em set not null;

drop index if exists public.whatsapp_webhook_events_status_idx;

create index if not exists whatsapp_webhook_events_status_recebido_em_idx
    on public.whatsapp_webhook_events (status_processamento, recebido_em desc);

create index if not exists whatsapp_webhook_events_canal_recebido_em_idx
    on public.whatsapp_webhook_events (canal_id, recebido_em desc);

drop trigger if exists trg_whatsapp_webhook_events_set_atualizado_em on public.whatsapp_webhook_events;
create trigger trg_whatsapp_webhook_events_set_atualizado_em
before update on public.whatsapp_webhook_events
for each row
execute function public.set_atualizado_em();

create or replace view public.vw_maquinas_estado_atual as
select
    m.id as maquina_id,
    m.nome,
    m.tipo,
    m.status as status_operacional,
    s.id as sessao_atual_id,
    s.cliente_id as cliente_atual_id,
    s.iniciada_em as inicio_sessao_atual_em,
    timezone('America/Sao_Paulo', s.iniciada_em) as inicio_sessao_atual_local_em,
    case
        when s.id is not null then round((extract(epoch from (now() - s.iniciada_em)) / 60.0)::numeric, 2)
        else null
    end as tempo_decorrido_min,
    case
        when s.id is not null then round((extract(epoch from (now() - s.iniciada_em)) / 3600.0)::numeric, 4)
        else null
    end as tempo_decorrido_horas,
    (s.id is not null) as ocupada,
    case
        when m.status in ('manutencao', 'indisponivel', 'inativa') then m.status
        when s.id is not null then 'ocupada'
        else 'livre'
    end as status_exibicao,
    m.criado_em,
    m.atualizado_em,
    m.id as id,
    c.nome as cliente_atual_nome,
    timezone('America/Sao_Paulo', now()) as agora_local_em,
    case
        when m.status in ('manutencao', 'indisponivel', 'inativa') then m.status
        when s.id is not null then 'ocupada'
        else 'livre'
    end as status_atual
from public.maquinas m
left join lateral (
    select
        sx.id,
        sx.cliente_id,
        sx.iniciada_em
    from public.sessoes sx
    where sx.maquina_id = m.id
      and sx.status = 'aberta'
    order by sx.iniciada_em desc
    limit 1
) s on true
left join public.clientes c
    on c.id = s.cliente_id
   and c.deleted_at is null
where m.deleted_at is null;

create or replace view public.vw_maquinas_painel as
with painel_base as (
    select
        estado.*,
        floor(coalesce(estado.tempo_decorrido_horas, 0) * 3600)::bigint as tempo_decorrido_seg
    from public.vw_maquinas_estado_atual estado
)
select
    painel_base.id,
    painel_base.maquina_id,
    painel_base.nome,
    painel_base.tipo,
    painel_base.status_atual as status,
    painel_base.status_atual,
    painel_base.status_operacional,
    painel_base.ocupada,
    painel_base.cliente_atual_id,
    painel_base.cliente_atual_nome as cliente,
    painel_base.inicio_sessao_atual_em,
    painel_base.inicio_sessao_atual_local_em,
    painel_base.agora_local_em,
    painel_base.tempo_decorrido_min,
    painel_base.tempo_decorrido_horas,
    case
        when painel_base.tempo_decorrido_horas is null then null
        else
            lpad((painel_base.tempo_decorrido_seg / 3600)::text, 2, '0')
            || ':' ||
            lpad(((painel_base.tempo_decorrido_seg % 3600) / 60)::text, 2, '0')
            || ':' ||
            lpad((painel_base.tempo_decorrido_seg % 60)::text, 2, '0')
    end as tempo_decorrido_hms
from painel_base
order by painel_base.nome;

commit;
