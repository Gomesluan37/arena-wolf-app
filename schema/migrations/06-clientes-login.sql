begin;

set search_path = public, extensions;

create extension if not exists pgcrypto;
create extension if not exists citext;

alter table public.clientes
    add column if not exists usuario citext,
    add column if not exists senha_hash bytea,
    add column if not exists senha_algoritmo text not null default 'bcrypt',
    add column if not exists ultimo_login_em timestamptz;

update public.clientes
set senha_algoritmo = 'bcrypt'
where senha_algoritmo is null or btrim(senha_algoritmo) = '';

create unique index if not exists clientes_usuario_unique_idx
    on public.clientes (usuario)
    where usuario is not null and deleted_at is null;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'clientes_usuario_nao_vazio_chk'
          and conrelid = 'public.clientes'::regclass
    ) then
        alter table public.clientes
            add constraint clientes_usuario_nao_vazio_chk
            check (usuario is null or length(btrim(usuario::text)) >= 3) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'clientes_senha_hash_nao_vazia_chk'
          and conrelid = 'public.clientes'::regclass
    ) then
        alter table public.clientes
            add constraint clientes_senha_hash_nao_vazia_chk
            check (senha_hash is null or octet_length(senha_hash) > 0) not valid;
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'clientes_senha_algoritmo_chk'
          and conrelid = 'public.clientes'::regclass
    ) then
        alter table public.clientes
            add constraint clientes_senha_algoritmo_chk
            check (senha_algoritmo in ('bcrypt')) not valid;
    end if;
end $$;

comment on column public.clientes.usuario is
'Login unico do cliente para consultar a propria conta e saldo.';

comment on column public.clientes.senha_hash is
'Hash bcrypt da senha do cliente.';

comment on column public.clientes.ultimo_login_em is
'Ultimo acesso do cliente ao portal/API da propria conta.';

commit;
