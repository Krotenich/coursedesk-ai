from llm import ask_json


def parse_sections(text: str) -> dict[str, str]:
    """
    Разбивает каталог или правила магазина на разделы по заголовкам.
    """

    sections = {}

    # Разбиваем текст по заголовкам и пропускаем введение
    blocks = text.split("\n## ")[1:]

    for block in blocks:
        # Отделяем название раздела от описания
        title, _, content = block.partition("\n")

        # Убираем лишние пробелы и сохраняем в словарь
        sections[title.strip()] = content.strip()

    return sections


def course_period(title: str, dates: str, today: str) -> str:
    """Сравниваем даты потока из первой строки описания с датой магазина."""

    start, end = (part.partition(": ")[2] for part in dates.split(", "))
    months = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()

    def iso(value):
        day, month, year = value.split()
        return f"{year}-{months.index(month) + 1:02d}-{int(day):02d}"

    if today > iso(end):
        return f"Поток «{title}» проходил с {start} по {end}."
    if today < iso(start):
        return f"Поток «{title}» начнётся {start} и завершится {end}."
    return f"Поток «{title}» идёт с {start} по {end}."


def answer_course(title, sections, messages, calls, today):
    """Модель выбирает факты, а текст ответа берём из материалов магазина."""

    description = sections.get(title, "Курс не найден")
    description = description.replace(", нагрузка: ", "\n- Нагрузка: ")
    facts = [line.removeprefix("- ") for line in description.splitlines() if line.strip()]
    general = [line.removeprefix("- ") for line in sections["Как устроены курсы"].splitlines() if line.strip()]
    facts.extend(general)
    numbered = "\n".join(f"{i}. {fact}" for i, fact in enumerate(facts, 1))
    questions = [m["content"] for m in messages if m["role"] == "user"]

    prompt = (
        "Выбери факты для ответа на последний вопрос. Если последнее сообщение "
        "уточняет только название курса, учитывай предыдущий вопрос. "
        "Верни JSON. Поле topic: access — человек ждёт активации личного доступа, "
        "facts — спрашивает о самом курсе, включая дату старта или срок хранения записей. "
        "В lines укажи номера подходящих строк. Если ответа нет, верни пустой список.\n"
        f"Курс «{title}»\n{numbered}"
    )
    schema = {
        "type": "object",
        "properties": {
            "topic": {"type": "string", "enum": ["access", "facts"]},
            "lines": {"type": "array", "items": {"type": "integer"}, "maxItems": len(facts)}
        },
        "required": ["topic", "lines"]
    }
    result = ask_json([
        {"role": "system", "content": prompt},
        {"role": "user", "content": "\n".join(questions[-2:])}
    ], schema, calls)

    period = course_period(title, facts[0], today)
    if result.get("topic") == "access":
        recordings = next(line for line in general if line.startswith("Записи лекций"))
        return (
            f"Точный срок активации в описании курса не указан. {period} "
            f"По правилам магазина {recordings[0].lower() + recordings[1:]}."
        )

    selected = result.get("lines")
    if not isinstance(selected, list):
        selected = []
    facts[0] = period
    lines = [fact for i, fact in enumerate(facts, 1) if i in selected]
    if not lines:
        return f"В описании нет точного ответа на этот вопрос. {period}"
    if 1 not in selected:
        lines.insert(0, f"«{title}»")
    return "\n".join(lines)
