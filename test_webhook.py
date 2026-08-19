import hashlib
import hmac
import json
import os
import time

import requests
from dotenv import load_dotenv


def test_whatsapp_webhook() -> None:
    load_dotenv()
    url = "http://localhost:8000/webhooks/whatsapp"

    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "MOCK_ENTRY_ID",
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "5531983469381",
                                "phone_number_id": "MOCK_PHONE_ID",
                            },
                            "contacts": [
                                {
                                    "profile": {"name": "Usuario Teste"},
                                    "wa_id": "5531999999999",
                                }
                            ],
                            "messages": [
                                {
                                    "from": "5531999999999",
                                    "id": f"wamid.mock_{int(time.time())}",
                                    "timestamp": str(int(time.time())),
                                    "text": {"body": "Ola! Este e um teste do webhook da Arena Wolf."},
                                    "type": "text",
                                }
                            ],
                        },
                        "field": "messages",
                    }
                ],
            }
        ],
    }

    raw_body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}

    app_secret = (os.getenv("WHATSAPP_APP_SECRET") or "").strip()
    if app_secret:
        signature = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        headers["x-hub-signature-256"] = f"sha256={signature}"

    print(f"Enviando POST para {url}...")
    try:
        response = requests.post(url, data=raw_body, headers=headers, timeout=30)
        print(f"Status Code: {response.status_code}")
        print("Resposta:")
        try:
            print(json.dumps(response.json(), indent=2, ensure_ascii=False))
        except ValueError:
            print(response.text)
    except Exception as exc:
        print(f"Erro ao conectar: {exc}")
        print("\nCertifique-se de que o backend esta rodando (start-backend.bat ou run-backend.ps1)")


if __name__ == "__main__":
    test_whatsapp_webhook()
