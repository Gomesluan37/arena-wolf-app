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

create or replace function public.normalize_phone_br(p_value text)
returns text
language plpgsql
immutable
as $$
declare
    v_digits text;
begin
    if p_value is null then
        return null;
    end if;

    v_digits := regexp_replace(p_value, '\D', '', 'g');
    v_digits := regexp_replace(v_digits, '^0+', '');

    if v_digits = '' then
        return null;
    end if;

    if length(v_digits) in (10, 11) then
        v_digits := '55' || v_digits;
    end if;

    return v_digits;
end;
$$;

create or replace function public.legacy_ts_to_utc(
    p_value timestamp without time zone,
    p_source_timezone text default 'America/Sao_Paulo'
)
returns timestamptz
language sql
immutable
as $$
    select
        case
            when p_value is null then null
            else p_value at time zone p_source_timezone
        end
$$;

comment on function public.normalize_phone_br(text) is
'Normaliza telefones legados removendo caracteres nao numericos e prefixando 55 quando o numero vier apenas com DDD.';

comment on function public.legacy_ts_to_utc(timestamp without time zone, text) is
'Converte timestamps legados sem timezone assumindo um fuso de origem. O default da migracao e America/Sao_Paulo.';

commit;
