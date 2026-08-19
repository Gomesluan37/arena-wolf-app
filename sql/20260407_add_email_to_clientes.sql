alter table public.clientes
add column if not exists email text;

create unique index if not exists clientes_email_unique_idx
on public.clientes (lower(email))
where email is not null and btrim(email) <> '';
