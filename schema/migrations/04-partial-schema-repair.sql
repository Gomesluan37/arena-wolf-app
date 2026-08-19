begin;

set search_path = public, extensions;

create extension if not exists pgcrypto;
create extension if not exists citext;

create or replace function public.set_atualizado_em()
returns trigger
language plpgsql
as $$
begin
    new.atualizado_em = timezone('utc', now());
    return new;
end;
$$;

drop view if exists public.vw_maquinas_painel;
drop view if exists public.vw_maquinas_estado_atual;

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
            where senha_hash is null or senha_algoritmo is null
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
    alter column senha_algoritmo set default 'bcrypt',
    alter column atualizado_em set default timezone('utc', now());

create unique index if not exists funcionarios_usuario_unique_idx
    on public.funcionarios (usuario)
    where deleted_at is null;

create index if not exists funcionarios_cargo_idx
    on public.funcionarios (cargo)
    where deleted_at is null;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'funcionarios_usuario_nao_vazio_chk'
          and conrelid = 'public.funcionarios'::regclass
    ) then
        alter table public.funcionarios
            add constraint funcionarios_usuario_nao_vazio_chk
            check (length(btrim(usuario::text)) >= 3) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'funcionarios_nome_nao_vazio_chk'
          and conrelid = 'public.funcionarios'::regclass
    ) then
        alter table public.funcionarios
            add constraint funcionarios_nome_nao_vazio_chk
            check (length(btrim(nome)) >= 3) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'funcionarios_senha_hash_nao_vazia_chk'
          and conrelid = 'public.funcionarios'::regclass
    ) then
        alter table public.funcionarios
            add constraint funcionarios_senha_hash_nao_vazia_chk
            check (senha_hash is null or octet_length(senha_hash) > 0) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'funcionarios_senha_algoritmo_chk'
          and conrelid = 'public.funcionarios'::regclass
    ) then
        alter table public.funcionarios
            add constraint funcionarios_senha_algoritmo_chk
            check (senha_algoritmo in ('bcrypt', 'pgcrypto_crypt')) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'funcionarios_cargo_chk'
          and conrelid = 'public.funcionarios'::regclass
    ) then
        alter table public.funcionarios
            add constraint funcionarios_cargo_chk
            check (cargo in ('admin', 'gerente', 'atendente', 'operador')) not valid;
    end if;
end $$;

drop trigger if exists trg_funcionarios_set_atualizado_em on public.funcionarios;
create trigger trg_funcionarios_set_atualizado_em
before update on public.funcionarios
for each row
execute function public.set_atualizado_em();

alter table public.maquinas
    add column if not exists observacoes text,
    add column if not exists atualizado_em timestamptz,
    add column if not exists deleted_at timestamptz;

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
            using criado_em at time zone 'America/Sao_Paulo';
    end if;
end $$;

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'maquinas'
          and column_name = 'atualizado_em'
          and data_type = 'timestamp without time zone'
    ) then
        alter table public.maquinas
            alter column atualizado_em type timestamptz
            using atualizado_em at time zone 'America/Sao_Paulo';
    end if;
end $$;

update public.maquinas
set
    nome = btrim(nome),
    tipo = btrim(tipo),
    status = case
        when lower(coalesce(status, '')) in ('manutencao', 'indisponivel', 'inativa')
            then lower(status)
        else 'disponivel'
    end,
    atualizado_em = coalesce(atualizado_em, criado_em, timezone('utc', now()));

alter table public.maquinas
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now());

create index if not exists maquinas_status_idx
    on public.maquinas (status)
    where deleted_at is null;

drop trigger if exists trg_maquinas_set_atualizado_em on public.maquinas;
create trigger trg_maquinas_set_atualizado_em
before update on public.maquinas
for each row
execute function public.set_atualizado_em();

do $$
begin
    if not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'iniciada_em'
    ) then
        alter table public.sessoes add column iniciada_em timestamptz;
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'inicio'
    ) then
        execute $sql$
            update public.sessoes
            set iniciada_em = coalesce(iniciada_em, inicio at time zone 'America/Sao_Paulo')
            where iniciada_em is null and inicio is not null
        $sql$;
    end if;
end $$;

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
            using iniciada_em at time zone 'America/Sao_Paulo';
    end if;
end $$;

do $$
begin
    if not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'encerrada_em'
    ) then
        alter table public.sessoes add column encerrada_em timestamptz;
    end if;

    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'sessoes'
          and column_name = 'fim'
    ) then
        execute $sql$
            update public.sessoes
            set encerrada_em = coalesce(encerrada_em, fim at time zone 'America/Sao_Paulo')
            where encerrada_em is null and fim is not null
        $sql$;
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
            using encerrada_em at time zone 'America/Sao_Paulo';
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
            using criado_em at time zone 'America/Sao_Paulo';
    end if;
end $$;

alter table public.sessoes
    add column if not exists funcionario_abertura_id uuid,
    add column if not exists funcionario_encerramento_id uuid,
    add column if not exists status text,
    add column if not exists observacoes text,
    add column if not exists atualizado_em timestamptz;

alter table public.sessoes
    alter column valor_cobrado type numeric(12,2) using round(coalesce(valor_cobrado, 0)::numeric, 2),
    alter column tempo_usado_min type numeric(10,2) using case
        when tempo_usado_min is null then null
        else round(tempo_usado_min::numeric, 2)
    end;

update public.sessoes
set
    status = coalesce(
        nullif(lower(btrim(status)), ''),
        case when encerrada_em is null then 'aberta' else 'encerrada' end
    ),
    atualizado_em = coalesce(atualizado_em, encerrada_em, iniciada_em, criado_em, timezone('utc', now()));

alter table public.sessoes
    alter column iniciada_em set default timezone('utc', now()),
    alter column criado_em set default timezone('utc', now()),
    alter column atualizado_em set default timezone('utc', now()),
    alter column valor_cobrado set default 0.00,
    alter column status set default 'aberta';

create unique index if not exists sessoes_maquina_aberta_unique_idx
    on public.sessoes (maquina_id)
    where status = 'aberta';

create index if not exists sessoes_cliente_id_iniciada_em_idx
    on public.sessoes (cliente_id, iniciada_em desc);

create index if not exists sessoes_maquina_id_iniciada_em_idx
    on public.sessoes (maquina_id, iniciada_em desc);

create index if not exists sessoes_status_iniciada_em_idx
    on public.sessoes (status, iniciada_em desc);

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'sessoes_funcionario_abertura_id_fkey'
          and conrelid = 'public.sessoes'::regclass
    ) then
        alter table public.sessoes
            add constraint sessoes_funcionario_abertura_id_fkey
            foreign key (funcionario_abertura_id)
            references public.funcionarios(id)
            on delete set null
            not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'sessoes_funcionario_encerramento_id_fkey'
          and conrelid = 'public.sessoes'::regclass
    ) then
        alter table public.sessoes
            add constraint sessoes_funcionario_encerramento_id_fkey
            foreign key (funcionario_encerramento_id)
            references public.funcionarios(id)
            on delete set null
            not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'sessoes_status_chk'
          and conrelid = 'public.sessoes'::regclass
    ) then
        alter table public.sessoes
            add constraint sessoes_status_chk
            check (status in ('aberta', 'encerrada', 'cancelada')) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'sessoes_tempo_usado_min_chk'
          and conrelid = 'public.sessoes'::regclass
    ) then
        alter table public.sessoes
            add constraint sessoes_tempo_usado_min_chk
            check (tempo_usado_min is null or tempo_usado_min >= 0) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'sessoes_valor_cobrado_chk'
          and conrelid = 'public.sessoes'::regclass
    ) then
        alter table public.sessoes
            add constraint sessoes_valor_cobrado_chk
            check (valor_cobrado >= 0) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'sessoes_datas_chk'
          and conrelid = 'public.sessoes'::regclass
    ) then
        alter table public.sessoes
            add constraint sessoes_datas_chk
            check (encerrada_em is null or encerrada_em >= iniciada_em) not valid;
    end if;
end $$;

drop trigger if exists trg_sessoes_set_atualizado_em on public.sessoes;
create trigger trg_sessoes_set_atualizado_em
before update on public.sessoes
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
      and coalesce(nullif(lower(btrim(sx.status)), ''), case when sx.encerrada_em is null then 'aberta' else 'encerrada' end) = 'aberta'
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
