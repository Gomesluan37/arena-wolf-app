-- Schema bootstrap for Arena Wolf
-- Ordem recomendada de execucao:
-- 00-init.sql
-- 01-clientes.sql
-- 02-funcionarios.sql
-- 03-maquinas.sql
-- 04-sessoes.sql
-- 05-financeiro.sql
-- 06-whatsapp-canais-e-contatos.sql
-- 07-whatsapp-conversas-e-mensagens.sql
-- 08-whatsapp-outbox-e-webhooks.sql

begin;

set search_path = public, extensions;

create extension if not exists "uuid-ossp";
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

comment on function public.set_atualizado_em() is
'Trigger generica para manter a coluna atualizado_em sempre em UTC.';

commit;
