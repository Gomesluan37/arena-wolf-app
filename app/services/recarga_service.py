from types import SimpleNamespace

from app.database import supabase
from app.services.schema_compat import as_float, normalize_recarga_record, resolve_funcionario_id


def registrar_recarga(
    cliente_id: str,
    tipo: str,
    valor: float,
    *,
    funcionario: str | None = None,
    descricao: str = "",
    origem: str = "manual",
    valor_financeiro: float | None = None,
):
    tipo_normalizado = (tipo or "").strip().lower()
    valor_normalizado = round(as_float(valor), 2)
    valor_financeiro_normalizado = (
        None if valor_financeiro is None else round(as_float(valor_financeiro), 2)
    )

    payload = {
        "cliente_id": cliente_id,
        "funcionario_id": resolve_funcionario_id(funcionario),
        "tipo": tipo_normalizado,
        "origem": (origem or "manual").strip().lower(),
        "descricao": (descricao or "").strip() or None,
    }

    if tipo_normalizado == "horas":
        payload["quantidade_horas"] = valor_normalizado
        payload["valor_financeiro"] = valor_financeiro_normalizado or 0
    elif tipo_normalizado == "dinheiro":
        payload["valor_financeiro"] = valor_normalizado
    elif tipo_normalizado == "horas_por_saldo":
        payload["quantidade_horas"] = valor_normalizado
        payload["valor_financeiro"] = valor_financeiro_normalizado
    elif tipo_normalizado == "ajuste":
        payload["quantidade_horas"] = valor_normalizado if valor_normalizado else None
        payload["valor_financeiro"] = valor_financeiro_normalizado
    else:
        raise ValueError("Tipo de recarga invalido.")

    return supabase.table("recargas").insert(payload).execute()


def listar_recargas_por_cliente(cliente_id: str):
    res = (
        supabase.table("recargas")
        .select("*")
        .eq("cliente_id", cliente_id)
        .order("criado_em", desc=True)
        .execute()
    )
    registros = [normalize_recarga_record(recarga) for recarga in (res.data or [])]
    return SimpleNamespace(data=registros)
