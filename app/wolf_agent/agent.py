from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

if __name__ == "__main__" and __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.security.config import WOLF_AGENT_POLL_SECONDS
from app.security.policy_engine import diagnose_security, execute_wolf_lock_command
from app.security.windows_identity import get_computer_name


BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


class WolfAgent:
    def __init__(self, api_url: str, token: str, computer_name: str | None = None):
        self.api_url = api_url.rstrip("/")
        self.token = token
        self.computer_name = (computer_name or get_computer_name()).strip()

    @property
    def headers(self) -> dict[str, str]:
        return {"X-Wolf-Agent-Token": self.token}

    def heartbeat(self) -> None:
        payload = diagnose_security()
        payload["computer_name"] = self.computer_name
        requests.post(
            f"{self.api_url}/wolf-lock/agent/heartbeat",
            json=payload,
            headers=self.headers,
            timeout=10,
        ).raise_for_status()

    def fetch_command(self) -> dict[str, Any] | None:
        response = requests.post(
            f"{self.api_url}/wolf-lock/agent/next-command",
            json={"computer_name": self.computer_name},
            headers=self.headers,
            timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
        return payload.get("command")

    def report_command(self, command_id: str, status: str, result: dict[str, Any] | None = None, error: str | None = None) -> None:
        requests.post(
            f"{self.api_url}/wolf-lock/agent/command-result",
            json={
                "computer_name": self.computer_name,
                "command_id": command_id,
                "status": status,
                "result": result or {},
                "error": error,
            },
            headers=self.headers,
            timeout=10,
        ).raise_for_status()

    def run_once(self) -> None:
        self.heartbeat()
        command = self.fetch_command()
        if not command:
            return

        command_id = command["id"]
        try:
            result = execute_wolf_lock_command(command["command"])
        except Exception as exc:
            self.report_command(command_id, "error", error=str(exc))
            return
        self.report_command(command_id, "success", result=result)
        self.heartbeat()

    def run_forever(self, poll_seconds: int) -> None:
        while True:
            try:
                self.run_once()
            except Exception as exc:
                print(f"Wolf Agent erro: {exc}", flush=True)
            time.sleep(max(5, poll_seconds))


def main() -> None:
    parser = argparse.ArgumentParser(description="Arena Wolf local security agent")
    parser.add_argument("--once", action="store_true", help="Executa uma rodada de heartbeat/comando.")
    parser.add_argument("--command", help="Executa um comando local diretamente, sem backend.")
    parser.add_argument("--api-url", default=os.getenv("ADMIN_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--token", default=os.getenv("WOLF_AGENT_TOKEN", ""))
    parser.add_argument("--computer-name", default=os.getenv("CLIENT_STATION_NAME", ""))
    parser.add_argument("--poll-seconds", type=int, default=WOLF_AGENT_POLL_SECONDS)
    args = parser.parse_args()

    if args.command:
        print(execute_wolf_lock_command(args.command))
        return

    if not args.token:
        raise SystemExit("Configure WOLF_AGENT_TOKEN no .env antes de iniciar o Wolf Agent.")

    agent = WolfAgent(args.api_url, args.token, args.computer_name or None)
    if args.once:
        agent.run_once()
    else:
        agent.run_forever(args.poll_seconds)


if __name__ == "__main__":
    main()
