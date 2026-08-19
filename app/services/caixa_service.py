from datetime import datetime, timedelta, timezone

from app.database import supabase
from app.services.schema_compat import as_float, resolve_funcionario_id

_CATEGORIA_ALIAS = {
    "avulso": "produto",
    "venda": "produto",
    "recarga": "recarga",
    "sessao": "sessao",
    "produto": "produto",
    "despesa": "despesa",
    "estorno": "estorno",
    "sangria": "sangria",
    "suprimento": "suprimento",
    "ajuste": "ajuste",
}
_TIPOS_VALIDOS = {"entrada", "saida", "ajuste"}


def _normalizar_categoria(categoria: str) -> tuple[str, dict]:
    categoria_legada = (categoria or "").strip().lower()
    metadata = {}
    categoria_normalizada = _CATEGORIA_ALIAS.get(categoria_legada, "ajuste")
    if categoria_legada and categoria_normalizada != categoria_legada:
        metadata["legacy_categoria"] = categoria_legada
    return categoria_normalizada, metadata


def registrar_movimentacao(
    tipo: str,
    categoria: str,
    valor: float,
    descricao: str = "",
    funcionario: str = "Sistema",
    *,
    cliente_id: str | None = None,
    recarga_id: str | None = None,
    sessao_id: str | None = None,
):
    tipo_normalizado = (tipo or "").strip().lower()
    if tipo_normalizado not in _TIPOS_VALIDOS:
        raise ValueError("Tipo de movimentacao invalido.")

    valor_normalizado = round(as_float(valor), 2)
    if valor_normalizado < 0:
        raise ValueError("Valor da movimentacao nao pode ser negativo.")

    categoria_normalizada, metadata = _normalizar_categoria(categoria)
    funcionario_id = resolve_funcionario_id(funcionario)
    if funcionario and not funcionario_id:
        metadata["legacy_funcionario"] = str(funcionario).strip()

    payload = {
        "tipo": tipo_normalizado,
        "categoria": categoria_normalizada,
        "valor": valor_normalizado,
        "descricao": (descricao or "").strip() or None,
        "cliente_id": cliente_id,
        "funcionario_id": funcionario_id,
        "recarga_id": recarga_id,
        "sessao_id": sessao_id,
        "metadata": metadata,
    }
    return supabase.table("movimentacoes").insert(payload).execute()


def listar_movimentacoes_hoje():
    agora_utc = datetime.now(timezone.utc)
    inicio = agora_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    fim = inicio + timedelta(days=1)
    return (
        supabase.table("movimentacoes")
        .select("*")
        .gte("criado_em", inicio.isoformat())
        .lt("criado_em", fim.isoformat())
        .order("criado_em", desc=True)
        .execute()
    )


def obter_resumo_hoje():
    res = listar_movimentacoes_hoje()
    movs = res.data if res and res.data else []

    total_entradas = sum(as_float(mov.get("valor")) for mov in movs if mov.get("tipo") == "entrada")
    total_saidas = sum(as_float(mov.get("valor")) for mov in movs if mov.get("tipo") == "saida")
    saldo_caixa = total_entradas - total_saidas

    entradas_recarga = sum(
        as_float(mov.get("valor")) for mov in movs if mov.get("categoria") == "recarga"
    )
    entradas_avulso = sum(
        as_float(mov.get("valor")) for mov in movs if mov.get("categoria") == "produto"
    )

    return {
        "entradas": total_entradas,
        "saidas": total_saidas,
        "saldo": saldo_caixa,
        "recargas": entradas_recarga,
        "avulsos": entradas_avulso,
        "contagem": len(movs),
    }
