begin;

set search_path = public;

create table if not exists public.funcionarios (
    id uuid primary key default gen_random_uuid(),
    usuario citext not null,
    senha_hash bytea not null,
    senha_algoritmo text not null default 'bcrypt',
    nome text not null,
    cargo text not null default 'admin',
    ultimo_login_em timestamptz,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    deleted_at timestamptz,
    constraint funcionarios_usuario_nao_vazio_chk
        check (length(btrim(usuario::text)) >= 3),
    constraint funcionarios_nome_nao_vazio_chk
        check (length(btrim(nome)) >= 3),
    constraint funcionarios_senha_hash_nao_vazia_chk
        check (octet_length(senha_hash) > 0),
    constraint funcionarios_senha_algoritmo_chk
        check (senha_algoritmo in ('bcrypt', 'pgcrypto_crypt')),
    constraint funcionarios_cargo_chk
        check (cargo in ('admin', 'gerente', 'atendente', 'operador')),
    constraint funcionarios_deleted_at_consistencia_chk
        check (deleted_at is null or deleted_at >= criado_em)
);

create unique index if not exists funcionarios_usuario_unique_idx
    on public.funcionarios (usuario)
    where deleted_at is null;

create index if not exists funcionarios_cargo_idx
    on public.funcionarios (cargo)
    where deleted_at is null;

drop trigger if exists trg_funcionarios_set_atualizado_em on public.funcionarios;
create trigger trg_funcionarios_set_atualizado_em
before update on public.funcionarios
for each row
execute function public.set_atualizado_em();

comment on table public.funcionarios is
'Usuarios internos do sistema. Senhas nunca devem ser armazenadas em texto puro.';

comment on column public.funcionarios.senha_hash is
'Hash binario da senha. Recomendado usar bcrypt no app ou convert_to(crypt(...), ''UTF8'') com pgcrypto.';

comment on column public.funcionarios.senha_algoritmo is
'Algoritmo usado no hash armazenado em senha_hash.';

comment on column public.funcionarios.deleted_at is
'Soft delete para desativacao sem perda de rastreabilidade historica.';

commit;
