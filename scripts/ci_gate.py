"""Проверка допуска по сохранённым оценкам. Запуск из корня проекта."""

import json
from pathlib import Path

import evaluate
from api import app


def main():
    report = Path(f"artifacts/{app.version}.json")
    release = json.loads(report.read_text(encoding="utf-8"))
    print(f"{app.version} · MLflow Run ID {release['run_id']}")

    # Сводка относится к конкретному коду агента, оценщику и учебным данным.
    for path, expected in release["sha256"].items():
        if evaluate.file_hash(path) != expected:
            raise SystemExit(f"Изменился {path}. Для выпуска нужны актуальные оценки.")

    rows = release["rows"]
    evaluate.check_batch(evaluate.read_rows(evaluate.DATASET), rows)
    metrics = evaluate.calculate_metrics(rows)
    evaluate.print_metrics(metrics)
    if not metrics["gate_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
