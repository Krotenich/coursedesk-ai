"""Ручной выпуск CourseDesk по сохранённой оценке из MLflow."""

from pathlib import Path

from airflow.sdk import DAG, Param, get_current_context, task


with DAG(
    dag_id="coursedesk_release",
    schedule=None,
    max_active_runs=1,
    params={
        "mlflow_run_id": Param(
            type="string",
            title="MLflow Run ID",
            description="Вставь 32-значный идентификатор запуска из эксперимента CourseDesk.",
            pattern="^[0-9a-f]{32}$",
        )
    },
) as dag:

    @task
    def prepare():
        import pipeline

        run_id = get_current_context()["params"]["mlflow_run_id"]
        # В режиме standalone все задачи видят один и тот же том Airflow.
        folder = Path("/opt/airflow/coursedesk") / run_id
        return pipeline.prepare(run_id, folder)

    @task
    def evaluate(job):
        import pipeline

        return pipeline.evaluate(job)

    @task
    def validate(report):
        import pipeline

        return pipeline.validate(report, save_reason=True)

    @task
    def publish(release):
        import pipeline

        return pipeline.publish(release)

    # Передача результата следующей задаче задаёт порядок их выполнения.
    job = prepare()
    report = evaluate(job)
    release = validate(report)
    publish(release)
