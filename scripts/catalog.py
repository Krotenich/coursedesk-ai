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


def get_course(title: str, sections: dict[str, str], today: str) -> str:
    """Возвращаем карточку курса и общие условия обучения."""

    dates, description = sections[title].split("\n", 1)
    period = course_period(title, dates, today)
    return f"{period}\n{description}\n{sections['Как устроены курсы']}"
