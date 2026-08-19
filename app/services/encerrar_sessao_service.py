from datetime import datetime, timezone

from app.database import supabase
from app.services.schema_compat import as_float, parse_datetime


def encerrar_sessao(maquina_id: str):
    # 1. Buscar Máquina (Check-before-Close)
    try:
        res_sessao = (
            supabase.table("sessoes")
            .select("*")
            .eq("maquina_id", maquina_id)
            .eq("status", "aberta")
            .order("iniciada_em", desc=True)
            .limit(1)
            .execute()
        )
    except Exception as e:
        raise RuntimeError(f"Erro ao acessar sessao da maquina: {e}") from e

    if not res_sessao.data:
        return {"aviso": "Maquina ja esta livre"}

    sessao = res_sessao.data[0]
    cliente_id = sessao.get("cliente_id")
    inicio_dt = parse_datetime(sessao.get("iniciada_em"))

    if not cliente_id or not inicio_dt:
        return {"aviso": "Sessao aberta inconsistente. Verifique os dados no banco."}

    agora = datetime.now(timezone.utc)
    tempo_segundos = max(0, (agora - inicio_dt).total_seconds())
    tempo_horas = tempo_segundos / 3600
    tempo_minutos = round(tempo_segundos / 60, 2)

    # 2. Atualizar Saldo do Cliente (Try-Except para nao travar a liberacao da maquina)
    saldo_restante = 0.0
    try:
        res_cli = supabase.table("clientes").select("*").eq("id", cliente_id).limit(1).execute()
        if res_cli.data:
            cliente = res_cli.data[0]
            saldo_atual = as_float(cliente.get("saldo_horas"))
            saldo_restante = max(0.0, saldo_atual - tempo_horas)
            (
                supabase.table("clientes")
                .update({"saldo_horas": round(saldo_restante, 2)})
                .eq("id", cliente_id)
                .execute()
            )
    except Exception as e:
        print(f"Erro ao debitar saldo: {e}")

    # 3. Finalizar Sessão no Histórico
    try:
        (
            supabase.table("sessoes")
            .update(
                {
                    "encerrada_em": agora.isoformat(),
                    "tempo_usado_min": tempo_minutos,
                    "status": "encerrada",
                }
            )
            .eq("id", sessao["id"])
            .execute()
        )
    except Exception as e:
        raise RuntimeError(f"Erro ao fechar registro de sessao: {e}") from e

    # 4. Liberar a Máquina (Ponto crítico que NÃO pode falhar)
    return {
        "tempo_usado": tempo_horas,
        "saldo_restante": saldo_restante,
        "cliente_id": cliente_id,
    }
