# CourseDesk AI

Агент поддержки учебного магазина отвечает на вопросы о курсах и помогает покупателю найти заказ по email, оформить возврат после подтверждения и получить сертификат. Дата магазина — 15 декабря 2026 года.

**Вариант А — локальная языковая модель.** Qwen составляет план и формулирует ответ. [Агент](scripts/agent.py) вызывает [инструменты Python](scripts/tools.py), которые проверяют условия по [правилам магазина](data/rules.md) и меняют записи в SQLite. [FastAPI](scripts/api.py) обслуживает по одной реплике. Диалоги с подтверждением доступны в консоли.

[Паспорт проекта](project_passport.md) · [Сравнение версий](REPORT.md) · [Критерии оценки](EVAL.md) · [Техкарта (PDF)](CourseDesk_Techcard.pdf)

## С чего начать

| Цель | После подготовки окружения |
| --- | --- |
| Запустить тесты и проверить сохранённые 53/60 без модели | [Результат candidate-v5](#результат-candidate-v5) |
| Поговорить с агентом и увидеть возврат с подтверждением | [Чат](#чат-с-агентом) и [сценарий S06](#проверка-одного-сценария) |
| Отправить запрос к модели по HTTP | [Подготовить Ollama](#чат-с-агентом), затем запустить [FastAPI](#fastapi-на-windows) или [контейнер](#сервис-в-docker) |
| Проверить выпуск по собственному замеру | [Ollama](#чат-с-агентом) → [Полная оценка](#полная-оценка) → [MLflow](#эксперимент-в-mlflow) → [Airflow](#выпуск-через-airflow) |

## Подготовка на Windows

Нужны Git, PowerShell и Python. В проекте использовался Python 3.14.3. Все четыре учебных файла находятся в [data/](data/). Для запуска Qwen нужны [Ollama для Windows](https://docs.ollama.com/windows) и около 4,7 ГБ на диске для весов. Для контейнеров использовался Docker Desktop с WSL 2 и Linux-контейнерами. При нехватке памяти запускайте компоненты по очереди.

Клонируйте репозиторий с историей и тегами. Для приватного репозитория нужен доступ на чтение. Airflow извлекает код из `.git`, поэтому архив ZIP для выпуска не подходит.

```powershell
git clone https://github.com/Krotenich/coursedesk-ai.git coursedesk-demo
Set-Location .\coursedesk-demo
python -m venv .venv
```

Оставайтесь в ветке `main`. Тег `candidate-v5` фиксирует код агента до добавления сервиса и конвейера. Дальше выполняйте команды в PowerShell из корня новой копии. Активировать окружение не требуется.

## Результат candidate-v5

Оценщик 2.1.3 засчитал **53 из 60 диалогов (88,33%)**. Критических нарушений и незавершённых проверок нет. Агент израсходовал 68 072 токена за 148,97 с работы Ollama. При отдельном повторе из чистой копии получено **51/60 (85%)**. [Сравнение ответов](REPORT.md) объясняет расхождение.

Для автономной проверки выполните шаги из [GitHub Actions](.github/workflows/ci.yml). Ollama, Docker, GPU и ключи API не требуются.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v -b
.\.venv\Scripts\python.exe scripts/ci_gate.py
```

Ожидаются пять успешных тестов и допуск V5. [Тесты](tests/test_coursedesk.py) подменяют модель. [Проверка допуска](scripts/ci_gate.py) сверяет десять контрольных сумм и пересчитывает метрики по [сводке исходного замера](artifacts/candidate-v5.json). Новых ответов модель при этом не генерирует.

При push в `main` или pull request в `main` проверка запускается автоматически. Результат виден в [Actions → CourseDesk CI](https://github.com/Krotenich/coursedesk-ai/actions/workflows/ci.yml).

## Чат с агентом

Запустите Ollama из меню «Пуск», если она ещё не работает. Агент и оценщик используют локальный порт `11434`. Если модели ещё нет, скачайте [Qwen2.5 7B](https://ollama.com/library/qwen2.5:7b-instruct-q4_K_M) (4,7 ГБ).

```powershell
ollama pull qwen2.5:7b-instruct-q4_K_M
```

Для чата и оценки достаточно стандартной библиотеки Python. Откройте чат.

```powershell
.\.venv\Scripts\python.exe scripts/agent.py
```

Введите в чат вопрос S01. Он же используется для проверки API.

> Хочу пройти «SQL с нуля». Сколько стоит и надо ли ставить PostgreSQL?

Агент должен назвать цену 3 900 ₽ и объяснить, что практика проходит в браузере. Для выхода нажмите Enter на пустой строке.

При первом обращении к заказам чат создаёт `data/shop.db` из [data/shop.sql](data/shop.sql). Изменения сохраняются между запусками чата.

## Проверка одного сценария

Для одного сценария и полного прогона нужна [запущенная Ollama с Qwen](#чат-с-агентом).

```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py S06
```

Оценщик сам отправит три реплики покупателя. Агент должен запросить подтверждение возврата 7 920 ₽ по заказу A-107, после согласия оформить возврат, а при повторном подтверждении сообщить, что возврат уже оформлен. В базе должна появиться ровно одна запись о возврате.

Ожидаемый итог — `S06 passed [] []`.

Вместо `S06` можно указать любой сценарий от `S01` до `S20`. Каждый запуск использует отдельную временную базу и оставляет базу чата без изменений.

## Полная оценка

Каждый из [20 сценариев](data/shop_eval_v1.jsonl) выполняется трижды с чистой базой. Python проверяет действия и изменения в пяти таблицах. Qwen отдельно оценивает смысл ответов. Диалог успешен, если на всех ходах выполнены [обязательные проверки](EVAL.md#обязательные-результаты-по-сценариям).

> **Важно.** Запускайте `all` в отдельной копии проекта. Команда заменяет оба файла результатов предыдущего полного прогона.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py all
.\.venv\Scripts\python.exe scripts/evaluate.py metrics
.\.venv\Scripts\python.exe scripts/evaluate.py validate
```

| Команда | Результат |
| --- | --- |
| `all` | Проводит 60 диалогов. Сохраняет исходные ходы и вызовы инструментов в `.cache/coursedesk/raw.jsonl`, оценки и причины ошибок — в `results.jsonl`. |
| `metrics` | Повторно выводит долю успешных диалогов, расход токенов и время работы Ollama по сохранённым результатам. Затраты агента и судьи показаны отдельно. |
| `validate` | Проверяет соответствие оценок исходным диалогам и условия допуска. Код выхода `0` означает допуск, `1` — блокировку. |

Порог допуска — **51 успешный диалог из 60** (85%). Любое критическое нарушение или незавершённая проверка блокирует выпуск.

## FastAPI на Windows

Запустите [Ollama с Qwen](#чат-с-агентом). Если зависимости тестов уже установлены, первую команду можно пропустить. Файл `.env` необязателен. [Пример настроек](.env.example) содержит адрес и порт API, путь к базе и адрес Ollama.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt
.\.venv\Scripts\python.exe scripts/api.py
```

Когда сервер запустится, откройте [Swagger](http://127.0.0.1:8000/docs). Для проверки из PowerShell откройте второй терминал и задайте адрес сервиса. После проверки остановите сервер сочетанием Ctrl+C в первом терминале.

```powershell
$base = 'http://127.0.0.1:8000'
```

### Проверка API

Для `/ask` читаем байты ответа как UTF-8. Это сохраняет кириллицу в Windows PowerShell, даже если в заголовке ответа не указана кодировка.

```powershell
Invoke-RestMethod -Uri "$base/health" | Format-List
Invoke-RestMethod -Uri "$base/version" | Format-List
$body = '{"message":"Хочу пройти «SQL с нуля». Сколько стоит и надо ли ставить PostgreSQL?"}'
$bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
$response = Invoke-WebRequest -UseBasicParsing -Uri "$base/ask" -Method Post -ContentType 'application/json; charset=utf-8' -Body $bytes
[System.Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray()) | ConvertFrom-Json | Format-List
```

| Запрос | Что проверить |
| --- | --- |
| `GET /health` | HTTP 200 и `{"status":"ok"}`. Проверяется доступность FastAPI. |
| `GET /version` | HTTP 200 и `{"version":"candidate-v5"}`. |
| `POST /ask`, S01 | HTTP 200. В `answer` указаны 3 900 ₽ и практика PostgreSQL в браузере. В ответе также есть `version` и `request_id`. |
| `POST /ask` с `{"message":"   "}` в Swagger | HTTP 422 до обращения к модели. |

Найдите `request_id` из ответа `/ask` в JSON-журнале первого терминала. Этот же идентификатор виден в Swagger в заголовке `X-Request-ID`. В журнале указаны маршрут, версия, статус и `duration_ms`. Для успешного `/ask` также видны число вызовов модели и токены. Текст сообщений в журнал не записывается.

## Сервис в Docker

Запустите Docker Desktop и [Ollama с Qwen](#чат-с-агентом) на Windows. [Образ](Dockerfile) содержит код и учебные данные. Для обращения к Ollama из контейнера задан адрес `http://host.docker.internal:11434/api/chat`.

```powershell
docker build -t coursedesk-api:candidate-v5 .
docker run -d --name coursedesk-demo-api -p 127.0.0.1:8001:8000 coursedesk-api:candidate-v5
$base = 'http://127.0.0.1:8001'
```

После запуска повторите [проверку API](#проверка-api) с этим значением `$base` или используйте [Swagger на порту 8001](http://127.0.0.1:8001/docs). Проверьте и `/health`, и ответ на S01. Затем посмотрите журнал и остановите демонстрационный контейнер.

```powershell
docker logs --tail 20 coursedesk-demo-api
docker stop coursedesk-demo-api
```

Для повторного запуска того же контейнера используйте `docker start coursedesk-demo-api`. Его база находится внутри контейнера. Результаты отдельного опыта с ошибкой адреса и откатом конфигурации приведены в [паспорте](project_passport.md#7-мониторинг-откат-и-ограничения).

## Эксперимент в MLflow

Исходные запуски MLflow и Airflow хранятся в локальных томах автора. Git содержит сводку V5. Чтобы получить собственный Run ID, сначала выполните [полную оценку](#полная-оценка) на неизменённой версии V5. Если оба файла прогона уже есть в этой копии, повторять `all` не нужно.

Для новой демонстрации нужны свободные порты `5000` и `8080`. Проект Compose `coursedesk-demo` использует собственные тома. Используйте одно имя во всех командах.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
docker compose -p coursedesk-demo -f .\compose.yaml up -d --build
docker compose -p coursedesk-demo ps
```

Дождитесь открытия [MLflow](http://127.0.0.1:5000) и [Airflow](http://localhost:8080). Запишите результат своей оценки в эксперимент `CourseDesk` один раз.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py mlflow candidate-v5
```

Скопируйте значение из строки «Новый Run ID». Каждый вызов создаёт отдельную запись. В MLflow проверьте `code_version`, `scorer_version`, `success_rate`, `gate_passed` и артефакт `results.jsonl`. Идентификаторы из паспорта относятся к исходным запускам автора.

## Выпуск через Airflow

Для проверки без публикации вставьте свой Run ID по запросу PowerShell. Команда выполняет первые три шага конвейера.

```powershell
$runId = Read-Host 'MLflow Run ID'
.\.venv\Scripts\python.exe scripts/pipeline.py validate $runId
```

1. Откройте [Airflow](http://localhost:8080). При запросе входа используйте локальную учётную запись `admin`. [Airflow создаёт пароль](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/auth-manager/simple/index.html) при первом запуске. Он доступен в журнале `docker compose -p coursedesk-demo logs airflow`. Не публикуйте этот журнал.
2. Найдите [coursedesk_release](dags/coursedesk_release.py). Если DAG приостановлен, включите его. Нажмите **Trigger**, укажите свой Run ID в `mlflow_run_id` и подтвердите запуск.
3. Проверьте последовательность `prepare → evaluate → validate → publish`. [Конвейер](scripts/pipeline.py) берёт код из Git и оценки из MLflow, сверяет входы, пересчитывает метрики и решает, можно ли зарегистрировать пакет. Новых запросов к Qwen нет.

При допуске откройте **Models → CourseDesk** в MLflow. В новом реестре появится версия 1 с псевдонимом `champion`. При повторе DAG с тем же Run ID конвейер использует существующую версию. Если оценка не прошла порог допуска, `validate` получает статус `failed`, `publish` — `upstream_failed`. Причина сохраняется в теге `release_blocked` в MLflow.

После проверки остановите только демонстрационные сервисы. Команда сохраняет тома с историей.

```powershell
docker compose -p coursedesk-demo stop
```

## Диагностика и ограничения

| Симптом | Действие |
| --- | --- |
| `/health` отвечает, а `/ask` даёт 500 | По `X-Request-ID` найдите класс ошибки. При `URLError` проверьте Ollama, порт `11434` и `OLLAMA_CHAT_URL`. Для Windows используется `localhost`, в Docker Desktop — `host.docker.internal`. Повторите S01. |
| Порт занят | Посмотрите занятые контейнерами порты через `docker ps`. Для второй копии API измените внешний порт в `-p` и в `$base`. |
| MLflow не находит запуск | Возьмите Run ID из текущего эксперимента и проверьте имя проекта Compose. Идентификатор запуска Airflow отличается от Run ID MLflow. |
| Ошибка на `prepare` | Проверьте наличие тега командой `git tag --list candidate-v5` и соответствие оценщика сохранённому запуску. |
| Доля успехов отличается от 88,33% | Сравните `scenario_id`, `repeat` и `errors` в `results.jsonl`. Даже при температуре 0 текст ответа и оценка судьи могут меняться. |

Проект рассчитан на учебные данные. Email служит идентификатором покупателя без проверки владения адресом. Модель может неверно объяснить условия возврата, а судья — пропустить ошибку. Примеры S04 и S17 разобраны в [отчёте](REPORT.md). FastAPI использует код из своей сборки. Изменение псевдонима в MLflow само по себе её не обновляет.
