"""API CourseDesk. Запуск из корня проекта командой python scripts/api.py."""

import json
import os
import sys
from contextlib import asynccontextmanager, redirect_stdout
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from agent import run_dialog
from database import DEFAULT_DB


load_dotenv(".env")
DB_PATH = Path(os.getenv("SHOP_DB_PATH", str(DEFAULT_DB)))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Агент V5 печатает заказы и ответы. В процессе API отключаем stdout
    # на всё время работы сервера. Журнал запросов пишем отдельно в stderr.
    with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
        yield


app = FastAPI(title="CourseDesk", version="candidate-v5", lifespan=lifespan)


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    message: str = Field(min_length=1)


class Answer(BaseModel):
    answer: str
    version: str
    request_id: str


@app.middleware("http")
async def log_request(request: Request, call_next):
    """Начинаем отсчёт до проверки ввода, чтобы видеть и отклонённые запросы."""
    started = perf_counter()
    entry = {"request_id": uuid4().hex, "version": app.version}
    request.state.entry = entry

    try:
        response = await call_next(request)
    except Exception as error:
        # В сообщении исключения могут быть данные покупателя.
        entry["error"] = type(error).__name__
        response = JSONResponse(status_code=500, content={"detail": "Ошибка обработки запроса."})

    # Берём шаблон маршрута без параметров URL и текста запроса.
    entry["route"] = getattr(request.scope.get("route"), "path", "unknown")
    entry["status"] = response.status_code
    entry["duration_ms"] = round((perf_counter() - started) * 1000, 2)
    print(json.dumps(entry), file=sys.stderr, flush=True)
    response.headers["X-Request-ID"] = entry["request_id"]
    return response


@app.get("/health")
def health():
    """Проверяем доступность API без обращения к модели."""
    return {"status": "ok"}


@app.get("/version")
def version():
    """Возвращаем версию агента в текущей сборке."""
    return {"version": app.version}


@app.post("/ask")
def ask(question: Question, request: Request) -> Answer:
    """Каждый запрос начинает отдельный диалог из одной реплики."""
    result = run_dialog([question.message], today="2026-12-15", db_path=DB_PATH)
    entry = request.state.entry
    entry["llm_calls"] = result["llm_calls"]
    entry["input_tokens"] = result["input_tokens"]
    entry["output_tokens"] = result["output_tokens"]
    return Answer(
        answer=result["turns"][0]["answer"],
        version=app.version,
        request_id=entry["request_id"],
    )


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=os.getenv("API_HOST", "127.0.0.1"),
        port=int(os.getenv("API_PORT", "8000")),
        access_log=False,
    )
