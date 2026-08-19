from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import quote
from typing import Any

import customtkinter as ctk
import requests
from dotenv import load_dotenv

if __name__ == "__main__" and __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


def _formatar_hms(horas_float: float) -> str:
    total_segundos = int(max(0, horas_float * 3600))
    horas = total_segundos // 3600
    minutos = (total_segundos % 3600) // 60
    segundos = total_segundos % 60
    return f"{horas:02d}:{minutos:02d}:{segundos:02d}"


def _float(valor: Any) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


class ClientStationApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.admin_api_url = (
            os.getenv("ADMIN_API_URL")
            or (sys.argv[1] if len(sys.argv) > 1 else "")
            or "http://127.0.0.1:8000"
        ).rstrip("/")
        self.station_name = (
            os.getenv("CLIENT_STATION_NAME")
            or (sys.argv[2] if len(sys.argv) > 2 else "")
            or "PC 01"
        ).strip()
        self.poll_interval_ms = int(os.getenv("CLIENT_STATION_POLL_SECONDS") or "3") * 1000

        self.title(f"ARENA WOLF - {self.station_name}")
        self.geometry("900x560")
        self.minsize(720, 460)
        self.configure(fg_color="#050b18")

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._montar_ui()
        self.atualizar_status()

    def _montar_ui(self) -> None:
        topo = ctk.CTkFrame(self, fg_color="#0b1730", corner_radius=0)
        topo.pack(fill="x")

        ctk.CTkLabel(
            topo,
            text="ARENA WOLF",
            font=ctk.CTkFont(size=28, weight="bold"),
            text_color="white",
        ).pack(side="left", padx=28, pady=18)

        self.lbl_estacao = ctk.CTkLabel(
            topo,
            text=self.station_name,
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#93c5fd",
        )
        self.lbl_estacao.pack(side="right", padx=28)

        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=36, pady=32)

        self.lbl_status = ctk.CTkLabel(
            corpo,
            text="CONECTANDO",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color="#facc15",
        )
        self.lbl_status.pack(pady=(8, 16))

        self.lbl_tempo = ctk.CTkLabel(
            corpo,
            text="00:00:00",
            font=ctk.CTkFont(size=76, weight="bold"),
            text_color="#facc15",
        )
        self.lbl_tempo.pack(pady=(0, 12))

        self.lbl_cliente = ctk.CTkLabel(
            corpo,
            text="Aguardando liberacao do administrador",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="white",
        )
        self.lbl_cliente.pack(pady=(0, 12))

        self.lbl_detalhes = ctk.CTkLabel(
            corpo,
            text="",
            font=ctk.CTkFont(size=15),
            text_color="#bfdbfe",
            justify="center",
        )
        self.lbl_detalhes.pack(pady=(0, 16))

        self.lbl_conexao = ctk.CTkLabel(
            corpo,
            text=f"Servidor: {self.admin_api_url}",
            font=ctk.CTkFont(size=12),
            text_color="#64748b",
        )
        self.lbl_conexao.pack(side="bottom", pady=8)

    def atualizar_status(self) -> None:
        try:
            payload = self._buscar_status()
            self._render_status(payload)
        except Exception as exc:
            self._render_erro(exc)
        finally:
            self.after(self.poll_interval_ms, self.atualizar_status)

    def _buscar_status(self) -> dict[str, Any]:
        station_path = quote(self.station_name, safe="")
        response = requests.get(
            f"{self.admin_api_url}/stations/{station_path}/status",
            timeout=5,
        )
        response.raise_for_status()
        return response.json()

    def _render_status(self, payload: dict[str, Any]) -> None:
        maquina = payload.get("maquina") or {}
        cliente = payload.get("cliente") or {}
        status = (maquina.get("status") or "livre").upper()
        restante = _float(payload.get("saldo_restante_horas"))
        usado = _float(payload.get("tempo_usado_horas"))
        saldo = _float(payload.get("saldo_horas"))

        self.lbl_conexao.configure(text=f"Conectado ao administrador: {self.admin_api_url}", text_color="#22c55e")

        if status == "OCUPADA":
            tempo_color = "#22c55e" if restante > 10 / 60 else "#facc15"
            if restante <= 1 / 60:
                tempo_color = "#ef4444"

            self.configure(fg_color="#07140d" if restante > 10 / 60 else "#1f1303")
            self.lbl_status.configure(text="LIBERADO", text_color=tempo_color)
            self.lbl_tempo.configure(text=_formatar_hms(restante), text_color=tempo_color)
            self.lbl_cliente.configure(text=cliente.get("nome") or "Cliente")
            self.lbl_detalhes.configure(
                text=(
                    f"Tempo usado: {_formatar_hms(usado)}\n"
                    f"Saldo inicial registrado: {saldo:.2f}h"
                )
            )
            return

        self.configure(fg_color="#050b18")
        self.lbl_status.configure(text="AGUARDANDO", text_color="#60a5fa")
        self.lbl_tempo.configure(text="00:00:00", text_color="#60a5fa")
        self.lbl_cliente.configure(text="Aguardando liberacao do administrador")
        self.lbl_detalhes.configure(text="Quando o admin iniciar uma sessao nesta maquina, o tempo aparece aqui.")

    def _render_erro(self, exc: Exception) -> None:
        detalhe = str(exc)
        if "Failed to establish a new connection" in detalhe or "10061" in detalhe:
            detalhe = (
                "Nao consegui conectar no administrador.\n"
                "Abra iniciar-admin-local.bat na maquina administradora e confira o IP."
            )
        elif "404" in detalhe:
            detalhe = (
                f"A estacao '{self.station_name}' nao existe no painel do administrador.\n"
                "Use PC 01 a PC 10 ou PS5 1 a PS5 3."
            )

        self.configure(fg_color="#180505")
        self.lbl_status.configure(text="SEM CONEXAO", text_color="#ef4444")
        self.lbl_tempo.configure(text="--:--:--", text_color="#ef4444")
        self.lbl_cliente.configure(text=self.station_name)
        self.lbl_detalhes.configure(text=detalhe)
        self.lbl_conexao.configure(text=f"Verifique ADMIN_API_URL: {self.admin_api_url}", text_color="#fca5a5")


if __name__ == "__main__":
    app = ClientStationApp()
    app.mainloop()
