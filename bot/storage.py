"""
Файл с данными пользователей (users_data.json) для переезда на другой сервер.

В него попадают клиенты, админы, блокировки, заказы, промокоды и подписки из панели
(вместе с ключами). Настройки и секреты (kylt.env) в файл НЕ попадают.

Если бот запускается с пустой базой и файл лежит в папке данных — всё загрузится само.
"""
import json
import logging
import os
import time

log = logging.getLogger("KYLT.storage")

FILE_NAME = "users_data.json"
FORMAT = "kylt-backup-1"

# таблица: (колонки, уникальный ключ)
TABLES = {
    "users": (("tg_id", "username", "full_name", "created_at", "reachable"), "tg_id"),
    "admins": (("tg_id", "added_by", "added_at"), "tg_id"),
    "blocked": (("tg_id", "blocked_by", "blocked_at"), "tg_id"),
    "promo_users": (("tg_id", "activated_at"), "tg_id"),
    # id заказа не переносим: на новом сервере он назначается заново
    "orders": (("tg_id", "tariff", "transaction_id", "pay_url", "status", "created_at",
                "next_check", "target_expire", "admin_warned", "amount"), "transaction_id"),
}

# поля пользователя панели, нужные, чтобы пересоздать его с тем же ключом
SUB_FIELDS = ("username", "telegramId", "status", "expireAt", "shortUuid", "vlessUuid",
              "trojanPassword", "ssPassword", "trafficLimitBytes", "trafficLimitStrategy",
              "hwidDeviceLimit", "description", "subscriptionUrl")


def init_tables(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(tg_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT,
        created_at REAL NOT NULL, reachable INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS admins(tg_id INTEGER PRIMARY KEY, added_by INTEGER, added_at REAL);
    CREATE TABLE IF NOT EXISTS blocked(tg_id INTEGER PRIMARY KEY, blocked_by INTEGER, blocked_at REAL);
    CREATE TABLE IF NOT EXISTS subscriptions(tg_id INTEGER PRIMARY KEY, data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
    """)
    # клиенты, которые были в базе до появления таблицы users
    db.execute("INSERT OR IGNORE INTO users(tg_id,created_at) "
               "SELECT tg_id, MIN(created_at) FROM orders GROUP BY tg_id")
    db.execute("INSERT OR IGNORE INTO users(tg_id,created_at) SELECT tg_id, activated_at FROM promo_users")
    db.commit()


def save_subscriptions(db, panel_users: list):
    """Запоминает подписки из панели. Отсутствующие в панели не удаляются:
    пустая новая панель не должна стереть резервную копию."""
    for u in panel_users:
        data = {k: u.get(k) for k in SUB_FIELDS}
        db.execute("INSERT OR REPLACE INTO subscriptions(tg_id,data) VALUES(?,?)",
                   (u["telegramId"], json.dumps(data, ensure_ascii=False)))
        db.execute("INSERT OR IGNORE INTO users(tg_id,created_at) VALUES(?,?)", (u["telegramId"], time.time()))
    db.commit()


def subscriptions(db) -> list:
    return [json.loads(r["data"]) for r in db.execute("SELECT data FROM subscriptions")]


def export(db, data_dir: str) -> str:
    """Записывает файл целиком и атомарно; прошлая версия остаётся в .bak."""
    data = {"format": FORMAT, "saved_at": time.time()}
    for table, (cols, key) in TABLES.items():
        rows = db.execute(f"SELECT {','.join(cols)} FROM {table} ORDER BY {key}")
        data[table] = [dict(r) for r in rows]
    data["subscriptions"] = subscriptions(db)

    path = os.path.join(data_dir, FILE_NAME)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # внутри ключи клиентов
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(path):
        os.replace(path, path + ".bak")
    os.replace(tmp, path)
    return path


def restore(db, raw: bytes) -> dict:
    """Добавляет в базу записи из файла. Уже существующие не меняются.
    ValueError — файл не подходит (база при этом не изменяется)."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        if data.get("format") != FORMAT:
            raise ValueError("это не файл данных бота")
        added = {}
        with db:   # одна транзакция: при ошибке откатится всё
            for table, (cols, _) in TABLES.items():
                added[table] = 0
                for row in data.get(table, []):
                    values = [row.get(c) for c in cols]
                    # старые неоплаченные счета не оживляем
                    if table == "orders" and row.get("status") == "pending" \
                            and time.time() - row["created_at"] > 86400:
                        values[cols.index("status")] = "canceled"
                    cur = db.execute(f"INSERT OR IGNORE INTO {table}({','.join(cols)}) "
                                     f"VALUES({','.join('?' * len(cols))})", values)
                    added[table] += cur.rowcount
            added["subscriptions"] = 0
            for sub in data.get("subscriptions", []):
                cur = db.execute("INSERT OR IGNORE INTO subscriptions(tg_id,data) VALUES(?,?)",
                                 (int(sub["telegramId"]), json.dumps(sub, ensure_ascii=False)))
                added["subscriptions"] += cur.rowcount
        return added
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError("это не файл данных бота") from e
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f"файл повреждён ({type(e).__name__})") from e


def autoload(db, data_dir: str):
    """Новый сервер: база пустая, а файл данных есть — загружаем."""
    path = os.path.join(data_dir, FILE_NAME)
    if not os.path.exists(path) or db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        return
    try:
        with open(path, "rb") as f:
            log.info("Данные восстановлены из %s: %s", path, restore(db, f.read()))
    except ValueError as e:
        # сохраняем испорченный файл, чтобы его не перезаписала пустая копия
        os.replace(path, f"{path}.broken-{int(time.time())}")
        log.error("Файл данных не загружен: %s", e)
