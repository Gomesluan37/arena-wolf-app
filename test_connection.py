from app.database import get_supabase_host, supabase

try:
    clientes = supabase.table("clientes").select("*").is_("deleted_at", "null").execute()
    print(f"Sucesso! Clientes encontrados: {len(clientes.data)}")
    maquinas = supabase.table("maquinas").select("*").is_("deleted_at", "null").execute()
    print(f"Sucesso! Maquinas encontradas: {len(maquinas.data)}")
    print(f"Banco: {get_supabase_host()}")
except Exception as e:
    print(f"Erro ao conectar ao banco: {e}")
