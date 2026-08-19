from app.services.schema_check_service import run_schema_preflight


def main():
    report = run_schema_preflight()
    print(f"Host: {report.get('host')}")
    print(f"Status: {'OK' if report.get('ok') else 'ERRO'}")
    print(report.get("message"))
    print()

    for check in report.get("checks", []):
        status = "OK" if check.get("ok") else "FALHOU"
        print(f"[{status}] {check['label']} -> {check['schema_file']}")
        if check.get("error"):
            print(f"    {check['error']}")


if __name__ == "__main__":
    main()
