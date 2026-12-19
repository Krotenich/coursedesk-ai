"""Выпуск CourseDesk по сохранённому запуску MLflow. Запускать из корня проекта."""

import argparse
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import mlflow
from mlflow.models import Model

import evaluate as scorer


NAME = "CourseDesk"
DATA = ("data/courses.md", "data/rules.md", "data/shop.sql")
FILES = (
    "scripts/agent.py", "scripts/llm.py", "scripts/catalog.py",
    "scripts/tools.py", "scripts/database.py", "requirements.txt", *DATA,
)

mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", scorer.TRACKING))
client = mlflow.MlflowClient()


def prepare(run_id, folder):
    """Берём результаты из MLflow, а файлы агента из Git по тегу этого запуска."""
    run = client.get_run(run_id)
    tags = run.data.tags
    if run.info.status != "FINISHED":
        raise ValueError("Для выпуска нужен успешно завершённый запуск MLflow.")
    if tags["scorer_sha256"] != scorer.file_hash(scorer.__file__):
        raise ValueError("Оценщик отличается от сохранённого в MLflow.")

    tag = tags["code_version"]
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"], text=True
    ).strip()
    print(f"prepare · {tag} · {commit[:7]} · Run ID {run_id}")

    # git show читает именно этот коммит, не переключая рабочую ветку.
    for name in FILES:
        target = Path(folder) / "agent" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(subprocess.check_output(["git", "show", f"{commit}:{name}"]))
    print("Файлы агента ·", ", ".join(FILES))

    for name in (scorer.DATASET.name, scorer.RESULTS.name):
        client.download_artifacts(run_id, name, str(folder))

    return {
        "folder": str(folder), "run_id": run_id, "code_version": tag, "git_commit": commit,
        "model": run.data.params["model"], "temperature": run.data.params["temperature"],
        "source_sha256": tags["source_sha256"], "scorer_sha256": tags["scorer_sha256"],
        "saved_gate": run.data.metrics["gate_passed"],
    }


def evaluate(job):
    """Считаем метрики по сохранённым оценкам. Агент и судья не вызываются."""
    folder = Path(job["folder"])
    dataset = folder / scorer.DATASET.name
    rows = scorer.read_rows(folder / scorer.RESULTS.name)
    scorer.check_batch(scorer.read_rows(dataset), rows)

    # Сопоставляем оценки с теми данными, которые войдут в выпуск.
    inputs = {Path(p).name: scorer.file_hash(folder / "agent" / p) for p in DATA}
    inputs[dataset.name] = scorer.file_hash(dataset)
    if any(row["inputs"] != inputs or row["scorer_sha256"] != job["scorer_sha256"]
           or row["source_sha256"] != job["source_sha256"] for row in rows):
        raise ValueError("Данные, оценщик или исходные диалоги не соответствуют запуску.")

    metrics = scorer.calculate_metrics(rows)
    print(f"evaluate · оценщик {scorer.SCORER} · {metrics['passed']}/{metrics['runs']}")
    return {**job, "metrics": metrics}


def validate(report, save_reason=False):
    """Используем решение оценщика без повторного определения порога."""
    metrics = report["metrics"]
    scorer.print_metrics(metrics)
    if metrics["gate_passed"] != report["saved_gate"]:
        raise ValueError("validate · решение о допуске отличается от записи в MLflow.")
    if not metrics["gate_passed"]:
        reason = (
            f"Успех {metrics['success_rate']:.2%} при пороге {scorer.PASS_PERCENT}%. "
            f"Диалогов с критическими нарушениями — {metrics['critical']}, "
            f"с незавершёнными проверками — {metrics['unresolved']}."
        )
        if save_reason:
            client.set_tag(report["run_id"], "release_blocked", reason)
        raise ValueError(f"validate · выпуск заблокирован. {reason}")

    print("validate · выпуск разрешён")
    return {
        "folder": report["folder"], "run_id": report["run_id"],
        "model": report["model"], "temperature": report["temperature"],
        "tags": {"code_version": report["code_version"], "git_commit": report["git_commit"],
                 "scorer_version": scorer.SCORER},
    }


def publish(release):
    """Регистрируем пакет агента и назначаем действующую версию."""
    run_id = release["run_id"]
    tags = release["tags"]
    versions = client.search_model_versions(f"name = '{NAME}' AND run_id = '{run_id}'")
    if versions:
        version = versions[0].version
        champion = client.get_registered_model(NAME).aliases.get("champion")
        if champion:
            print(f"publish · {NAME} v{version} уже зарегистрирована · champion остаётся v{champion}")
            return version
    else:
        folder = Path(release["folder"]) / "agent"
        model = Model(run_id=run_id, artifact_path="agent", metadata=tags)
        model.add_flavor("coursedesk", entry_point="scripts/agent.py:run_dialog",
                         model=release["model"], temperature=release["temperature"])
        model.save(folder / "MLmodel")
        client.log_artifacts(run_id, str(folder), artifact_path="agent")
        version = mlflow.register_model(f"runs:/{run_id}/agent", NAME, tags=tags).version

    client.set_registered_model_alias(NAME, "champion", version)
    print(f"publish · {NAME} v{version} · {tags['code_version']} · champion")
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["validate", "publish"])
    parser.add_argument("run_id")
    args = parser.parse_args()

    with TemporaryDirectory() as folder:
        job = prepare(args.run_id, folder)
        report = evaluate(job)
        release = validate(report, save_reason=args.command == "publish")
        if args.command == "publish":
            publish(release)


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        raise SystemExit(str(error)) from None
