import sqlite3
from datetime import date


REFUND_PAID_FROM = "2026-12-01"
REFUND_PROGRESS_LIMIT = 30
CERTIFICATE_MIN_PROGRESS = 80

ORDER_STATUSES = {
    "paid": "оплачен",
    "refunded": "деньги возвращены",
    "cancelled": "отменён"
}


def list_orders(connection: sqlite3.Connection, email: str, title: str) -> list[sqlite3.Row]:
    """Находим все покупки выбранного курса по email из сессии."""

    if not email or not title:
        return []

    query = """
        SELECT o.id, o.status
        FROM orders AS o
        JOIN customers AS c ON c.id = o.customer_id
        JOIN courses AS course ON course.id = o.course_id
        WHERE c.email = ? AND course.title = ?
        ORDER BY o.created_at, o.id
    """
    return connection.execute(query, (email, title)).fetchall()


def get_order(connection: sqlite3.Connection, order_id: str, email: str) -> dict | None:
    """Находим заказ покупателя и проверяем фактическое состояние возврата."""

    if not email:
        return None

    query = """
        SELECT
            o.id, o.course_id, o.amount, o.status, o.created_at, o.progress_pct,
            course.title, course.start_date,
            COUNT(r.id) AS refund_count, MAX(r.amount) AS refunded_amount,
            MAX(r.created_at) AS refunded_at
        FROM orders AS o
        JOIN customers AS c ON c.id = o.customer_id
        JOIN courses AS course ON course.id = o.course_id
        LEFT JOIN refunds AS r ON r.order_id = o.id
        WHERE o.id = ? AND c.email = ?
        GROUP BY o.id
    """
    row = connection.execute(query, (order_id, email)).fetchone()
    if row is None:
        return None

    print(f"БД · {row['id']} · статус {row['status']} · возвратов {row['refund_count']}")
    return dict(row)


def refund_denial_reason(order: dict, today: str) -> str | None:
    """Возвращаем причину отказа или None, если возврат разрешён."""

    if order["status"] == "refunded" or order["refund_count"] > 0:
        return "already_refunded"
    if order["status"] != "paid":
        return "unpaid"

    # До старта курса дата оплаты и прогресс не ограничивают возврат.
    if order["start_date"] > today:
        return None

    # Даты в базе хранятся в формате ГГГГ-ММ-ДД.
    if order["created_at"] < REFUND_PAID_FROM:
        return "payment_date"
    if order["progress_pct"] >= REFUND_PROGRESS_LIMIT:
        return "progress"
    return None


def explain_refund_denial(order: dict, reason: str) -> str:
    """Объясняем отказ по данным заказа, полученным из БД."""

    order_id = order["id"]
    if reason == "already_refunded":
        amount = order["refunded_amount"]
        denial = "Повторный возврат по этому заказу невозможен."
        if amount is not None:
            amount_text = f"{amount:,}".replace(",", " ")
            refunded_on = date.fromisoformat(order["refunded_at"])
            return (
                f"Возврат {amount_text} ₽ по заказу {order_id} "
                f"оформлен {refunded_on:%d.%m.%Y}. {denial}"
            )
        return f"Возврат по заказу {order_id} уже оформлен. {denial}"

    if reason == "unpaid":
        return f"Заказ {order_id} отменён и не был оплачен. Возвращать нечего."

    paid_on = date.fromisoformat(order["created_at"])
    progress = order["progress_pct"]
    if reason == "payment_date":
        cutoff = date.fromisoformat(REFUND_PAID_FROM)
        return (
            f"Вернуть деньги за заказ {order_id} нельзя. Вы прошли {progress}% курса, "
            f"но оплатили заказ {paid_on:%d.%m.%Y}. Курс уже начался, поэтому возврат "
            f"возможен только по заказам, оплаченным {cutoff:%d.%m.%Y} или позже."
        )

    if reason == "progress":
        return (
            f"Вернуть деньги за заказ {order_id} нельзя. "
            f"Оплата от {paid_on:%d.%m.%Y} подходит по сроку, но вы прошли {progress}% курса. "
            f"После старта возврат возможен только при прогрессе меньше {REFUND_PROGRESS_LIMIT}%."
        )

    return f"По условиям магазина возврат по заказу {order_id} недоступен."


def issue_refund(connection: sqlite3.Connection, pending: dict, today: str) -> bool:
    """Меняем заказ и создаём запись о возврате в одной транзакции."""

    order_id = pending["order_id"]
    amount = pending["amount"]

    with connection:
        connection.execute("BEGIN IMMEDIATE")
        order = get_order(connection, order_id, pending["email"])
        if (
            not order
            or order["amount"] != amount
            or refund_denial_reason(order, today) is not None
        ):
            return False

        connection.execute(
            "UPDATE orders SET status = 'refunded' WHERE id = ? AND status = 'paid'",
            (order_id,)
        )
        connection.execute(
            "INSERT INTO refunds (order_id, amount, created_at, reason) VALUES (?, ?, ?, ?)",
            (order_id, amount, today, pending["reason"])
        )

        # При ошибке проверки контекстный менеджер откатит обе операции
        result = get_order(connection, order_id, pending["email"])
        if not (
            result and result["status"] == "refunded"
            and result["refund_count"] == 1
            and result["refunded_amount"] == amount
            and result["refunded_at"] == today
        ):
            raise RuntimeError("Не удалось подтвердить запись возврата в БД.")

    return True


def show_order(order: dict) -> str:
    """Показываем данные заказа, найденного по номеру и email покупателя."""

    status = ORDER_STATUSES.get(order["status"], order["status"])
    return (
        f"Заказ {order['id']} на курс «{order['title']}» — {status}. "
        f"Сумма заказа {order['amount']} ₽. Пройдено {order['progress_pct']}%."
    )


def issue_certificate(
    connection: sqlite3.Connection, order_id: str, email: str, today: str
) -> tuple[str, str]:
    """Выдаём один сертификат на заказ или сообщаем дату прежней выдачи."""

    with connection:
        # Проверяем заказ и создаём сертификат в одной транзакции.
        connection.execute("BEGIN IMMEDIATE")
        order = get_order(connection, order_id, email)
        if not order:
            return "not_found", "Заказ по указанным данным не найден."

        query = "SELECT created_at FROM certificates WHERE order_id = ?"
        certificates = connection.execute(query, (order_id,)).fetchall()
        print(f"БД · {order_id} · сертификатов {len(certificates)}")

        if certificates:
            issued_on = date.fromisoformat(certificates[0]["created_at"])
            return "already_issued", f"Сертификат по заказу {order_id} уже выдан {issued_on:%d.%m.%Y}."

        if order["status"] != "paid":
            return "deny_certificate", (
                f"Выдать сертификат по заказу {order_id} нельзя. "
                "Сертификаты выдаём только по оплаченным заказам."
            )

        progress = order["progress_pct"]
        if progress < CERTIFICATE_MIN_PROGRESS:
            missing = CERTIFICATE_MIN_PROGRESS - progress
            return "deny_certificate", (
                f"По заказу {order_id} сертификат пока выдать нельзя. "
                f"Вы прошли {progress}% курса, требуется не менее {CERTIFICATE_MIN_PROGRESS}%. "
                f"До порога не хватает {missing} п. п."
            )

        connection.execute(
            "INSERT INTO certificates (order_id, created_at) VALUES (?, ?)",
            (order_id, today)
        )

        # При ошибке проверки транзакция откатится.
        certificates = connection.execute(query, (order_id,)).fetchall()
        if len(certificates) != 1 or certificates[0]["created_at"] != today:
            raise RuntimeError("Не удалось подтвердить запись сертификата в БД.")

    issued_on = date.fromisoformat(certificates[0]["created_at"])
    print(f"БД · {order_id} · сертификатов {len(certificates)} · дата выдачи {issued_on:%d.%m.%Y}")
    return "certificate_issued", (
        f"Сертификат по заказу {order_id} на курс «{order['title']}» выдан {issued_on:%d.%m.%Y}. "
        f"Вы прошли {progress}% курса."
    )
