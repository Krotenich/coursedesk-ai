import sqlite3
from pathlib import Path


DEFAULT_DB = Path("data/shop.db")


def open_shop(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    """Открывает рабочую базу магазина или базу по указанному пути."""

    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row

    # Проверяем наличие таблиц в БД
    table = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' LIMIT 1"
    ).fetchone()

    # Если таблиц нет, загружаем исходные данные
    if table is None:
        connection.execute("PRAGMA foreign_keys = OFF")

        with open("data/shop.sql", encoding="utf-8") as file:
            connection.executescript(file.read())

        connection.commit()

    # Включаем проверку внешних ключей для дальнейшей работы
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


if __name__ == "__main__":
    connection = open_shop()
    connection.close()
