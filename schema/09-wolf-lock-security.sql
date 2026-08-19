create table if not exists public.wolf_pc_security (
    id uuid primary key default gen_random_uuid(),
    machine_id uuid null,
    computer_name text not null unique,
    current_user text null,
    mode text not null default 'unknown',
    client_mode boolean not null default false,
    maintenance_mode boolean not null default false,
    usb_storage_enabled boolean not null default false,
    policy_version text null,
    installed_policy_version text null,
    policy_status text not null default 'unknown',
    protections_total integer not null default 0,
    protections_active integer not null default 0,
    last_policy_apply timestamptz null,
    last_security_check timestamptz null,
    last_heartbeat timestamptz null,
    last_error text null,
    status text not null default 'offline',
    criado_em timestamptz not null default now(),
    atualizado_em timestamptz not null default now(),
    deleted_at timestamptz null
);

create table if not exists public.wolf_pc_security_commands (
    id uuid primary key default gen_random_uuid(),
    computer_name text not null,
    command text not null,
    status text not null default 'pending',
    requested_by text null,
    requested_at timestamptz not null default now(),
    started_at timestamptz null,
    finished_at timestamptz null,
    payload jsonb null,
    result jsonb null,
    error text null,
    criado_em timestamptz not null default now(),
    atualizado_em timestamptz not null default now(),
    deleted_at timestamptz null
);

create table if not exists public.wolf_pc_security_logs (
    id uuid primary key default gen_random_uuid(),
    computer_name text not null,
    current_user text null,
    action text not null,
    origin text null,
    policy_version text null,
    success boolean not null default false,
    details jsonb null,
    error text null,
    criado_em timestamptz not null default now(),
    atualizado_em timestamptz not null default now(),
    deleted_at timestamptz null
);

create index if not exists wolf_pc_security_computer_name_idx
    on public.wolf_pc_security (computer_name)
    where deleted_at is null;

create index if not exists wolf_pc_security_commands_pending_idx
    on public.wolf_pc_security_commands (computer_name, status, requested_at)
    where deleted_at is null;

create index if not exists wolf_pc_security_logs_computer_idx
    on public.wolf_pc_security_logs (computer_name, criado_em desc)
    where deleted_at is null;

