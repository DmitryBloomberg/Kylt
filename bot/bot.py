"""
КУЛЬТ — Telegram-бот мастерской красоты.

Клиентам: запись на сеанс (календарь + свободные слоты), «Мои записи» с переносом/отменой,
прайс, акции, контакты, профиль, напоминания о сеансе, оценка визита.
Админу (/admin): расписание, управление записями, клиенты, статистика,
рассылки (текст/фото), акции, закрытие дней.

Всё управление — inline-кнопками. Данные — SQLite (KYLT_DATA_DIR/kylt.db).
Настройки берутся из переменных окружения (их задаёт install.sh).
"""
import asyncio
import calendar
import html
import json
import logging
import os
import re
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand, BotCommandScopeChat, CallbackQuery, InlineKeyboardButton,
    InlineKeyboardMarkup, KeyboardButton, Message, ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

log = logging.getLogger("kylt")

# ============================ НАСТРОЙКИ ============================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMINS = {int(x) for x in re.split(r"[,\s]+", os.environ.get("ADMIN_ID", "")) if x.isdigit()}
DATA_DIR = os.environ.get("KYLT_DATA_DIR", ".")
TZ = ZoneInfo(os.environ.get("KYLT_TZ") or "Europe/Moscow")

SALON = os.environ.get("KYLT_SALON", "КУЛЬТ")
ADDRESS = os.environ.get("KYLT_ADDRESS", "Чечерский проезд, 122к1")
PHONE = os.environ.get("KYLT_PHONE", "+7 903 286-72-32")
MANAGER_TG = os.environ.get("KYLT_MANAGER_TG", "julia_parazyan")
CHANNEL_TG = os.environ.get("KYLT_CHANNEL_TG", "cult_beauty_workshop")
MAP_URL = os.environ.get("KYLT_MAP_URL", "https://yandex.ru/maps/?pt=37.5151187,55.5254452&z=17&l=map")

WORK_START = int(os.environ.get("KYLT_WORK_START", "10"))     # первый сеанс в 10:00
WORK_END = int(os.environ.get("KYLT_WORK_END", "20"))         # последний сеанс заканчивается в 20:00
SLOT_MIN = int(os.environ.get("KYLT_SLOT_MIN", "60"))         # шаг слотов, минут
CAPACITY = int(os.environ.get("KYLT_CAPACITY", "1"))          # сколько записей на одно время (мастеров)
HORIZON_DAYS = int(os.environ.get("KYLT_HORIZON_DAYS", "60"))  # на сколько дней вперёд можно записаться
MIN_LEAD_MIN = int(os.environ.get("KYLT_MIN_LEAD_MIN", "60"))  # минимум за сколько минут можно записаться
MAX_ACTIVE = int(os.environ.get("KYLT_MAX_ACTIVE", "5"))      # максимум активных записей у клиента

SERVICES_FILE = os.path.join(DATA_DIR, "services.json")
DB_FILE = os.path.join(DATA_DIR, "kylt.db")

WD = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
MONTHS = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль",
          "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]

CATEGORY_NAMES = {
    "laser_epilation_standart": "Лазерная эпиляция (стандарт)",
    "laser_epilation_combo": "Лазерная эпиляция (комбо)",
    "sugaring_waxing_women_standart": "Шугаринг / воск (женский)",
    "eyelash_extensions_and_styling": "Наращивание и стайлинг ресниц",
    "permanent_makeup": "Перманентный макияж",
    "hardware_and_massage": "Аппаратные процедуры и массаж",
    "peelings_and_face_cleansing": "Пилинги и чистка лица",
    "injection_cosmetology_biorevitalization_mesotherapy": "Инъекционная косметология",
    "collagen_therapy": "Коллагенотерапия",
    "contour_plastic_and_botulinum_therapy": "Контурная пластика / ботулинотерапия",
    "microneedling_and_monaco_cocktail": "Микронидлинг / коктейль Монако",
    "laser_epilation_men": "Лазерная эпиляция (мужской)",
    "brows_and_makeup": "Брови и макияж",
    "face_massage_and_milium_removal": "Массаж лица / удаление милиумов",
}
GROUP_NAMES = {
    "complexes": "Комплексы", "face": "Лицо", "hair": "Волосы", "around_eyes": "Область вокруг глаз",
    "lipolytics": "Липолитики", "lips": "Губы", "botulinum_therapy": "Ботулинотерапия",
}
STATUS_LABEL = {
    "confirmed": "✅ Подтверждена", "done": "✔️ Выполнена",
    "cancelled": "❌ Отменена", "no_show": "🚫 Клиент не пришёл",
}

# Напоминания: (ключ, за сколько до начала)
OFFSETS = [("7d", timedelta(days=7)), ("3d", timedelta(days=3)),
           ("1d", timedelta(days=1)), ("2h", timedelta(hours=2))]
QUIET_FROM, QUIET_TO = 21, 9   # «тихие часы» для напоминаний за 7/3/1 день


# ============================ УТИЛИТЫ ============================
def now() -> datetime:
    return datetime.now(TZ).replace(tzinfo=None)


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


def money(n: int) -> str:
    return f"{int(n):,}".replace(",", " ") + " ₽"


def fmt_dt(dt) -> str:
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return f"{WD[dt.weekday()]}, {dt.strftime('%d.%m.%Y')} в {dt.strftime('%H:%M')}"


def fmt_date(d) -> str:
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    return f"{WD[d.weekday()]}, {d.strftime('%d.%m.%Y')}"


def user_link(uid: int, name: str) -> str:
    return f'<a href="tg://user?id={uid}">{esc(name or uid)}</a>'


# ============================ БАЗА ДАННЫХ ============================
os.makedirs(DATA_DIR, exist_ok=True)
db = sqlite3.connect(DB_FILE, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(
    tg_id INTEGER PRIMARY KEY, username TEXT DEFAULT '', first_name TEXT DEFAULT '',
    phone TEXT DEFAULT '', registered_at TEXT, blocked INTEGER DEFAULT 0,
    promo_sub INTEGER DEFAULT 1, unreachable INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS appointments(
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, service_name TEXT, category TEXT,
    price INTEGER DEFAULT 0, dt TEXT, status TEXT DEFAULT 'confirmed', created_at TEXT,
    client_confirmed INTEGER DEFAULT 0, reminders TEXT DEFAULT '[]', rating INTEGER, cancelled_by TEXT);
CREATE INDEX IF NOT EXISTS ix_appt_dt ON appointments(dt, status);
CREATE INDEX IF NOT EXISTS ix_appt_user ON appointments(user_id);
CREATE TABLE IF NOT EXISTS promos(
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, text TEXT, valid_until TEXT,
    active INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS closed_days(day TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
""")
db.commit()


def q(sql: str, args=()) -> list:
    return db.execute(sql, args).fetchall()


def q1(sql: str, args=()):
    return db.execute(sql, args).fetchone()


def ex(sql: str, args=()):
    cur = db.execute(sql, args)
    db.commit()
    return cur


def meta_get(k: str, default=None):
    r = q1("SELECT v FROM meta WHERE k=?", (k,))
    return r["v"] if r else default


def meta_set(k: str, v: str):
    ex("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


def get_user(uid: int):
    return q1("SELECT * FROM users WHERE tg_id=?", (uid,))


def create_user(u, phone: str = ""):
    ex("INSERT INTO users(tg_id,username,first_name,phone,registered_at) VALUES(?,?,?,?,?) "
       "ON CONFLICT(tg_id) DO UPDATE SET phone=CASE WHEN excluded.phone!='' THEN excluded.phone ELSE users.phone END",
       (u.id, u.username or "", u.first_name or "", phone, now().isoformat(timespec="seconds")))
    return get_user(u.id)


def get_appt(aid: int):
    return q1("SELECT a.*, u.first_name, u.username, u.phone FROM appointments a "
              "LEFT JOIN users u ON u.tg_id=a.user_id WHERE a.id=?", (aid,))


def migrate_legacy():
    """Переносит данные старой версии бота (users/*.json, appointments.json), один раз."""
    if meta_get("legacy_migrated"):
        return
    n_u = n_a = 0
    users_dir = os.path.join(DATA_DIR, "users")
    if os.path.isdir(users_dir):
        for fn in os.listdir(users_dir):
            if not fn.endswith(".json"):
                continue
            try:
                with open(os.path.join(users_dir, fn), encoding="utf-8") as f:
                    u = json.load(f)
                ex("INSERT OR IGNORE INTO users(tg_id,username,first_name,phone,registered_at,blocked) VALUES(?,?,?,?,?,?)",
                   (u["telegram_id"], u.get("username", ""), u.get("first_name", ""), u.get("phone", ""),
                    u.get("registered_at", now().isoformat(timespec="seconds")), 1 if u.get("blocked") else 0))
                n_u += 1
            except Exception as e:
                log.warning("legacy user %s: %s", fn, e)
    appt_file = os.path.join(DATA_DIR, "appointments.json")
    if os.path.exists(appt_file):
        try:
            with open(appt_file, encoding="utf-8") as f:
                for a in json.load(f):
                    dt = datetime.fromisoformat(a["datetime"])
                    st = a.get("status", "confirmed")
                    if st == "confirmed" and dt < now() - timedelta(hours=2):
                        st = "done"
                    ex("INSERT INTO appointments(user_id,service_name,category,price,dt,status,created_at,reminders) "
                       "VALUES(?,?,?,?,?,?,?,?)",
                       (a["user_id"], a["service_name"], a.get("category", ""), int(a.get("price") or 0), iso(dt), st,
                        a.get("created_at", now().isoformat(timespec="seconds")),
                        json.dumps(sent_on_create(dt, now()) + ["fb"])))
                    n_a += 1
        except Exception as e:
            log.warning("legacy appointments: %s", e)
    meta_set("legacy_migrated", "1")
    if n_u or n_a:
        log.info("Перенесено из старой версии: клиентов %d, записей %d", n_u, n_a)


# ============================ ПРАЙС ============================
_svc = {"mtime": None, "data": {}}


def load_services() -> dict:
    try:
        m = os.path.getmtime(SERVICES_FILE)
        if m != _svc["mtime"]:
            with open(SERVICES_FILE, encoding="utf-8") as f:
                _svc["data"] = json.load(f)
            _svc["mtime"] = m
    except Exception as e:
        log.error("services.json: %s", e)
    return _svc["data"]


def categories() -> list:
    """[(ключ, название)] в порядке CATEGORY_NAMES, затем остальные."""
    s = load_services()
    out = [(k, n) for k, n in CATEGORY_NAMES.items() if k in s]
    for k, v in s.items():
        if k not in CATEGORY_NAMES and k != "promo" and isinstance(v, dict) and flat_items(v):
            out.append((k, k.replace("_", " ").capitalize()))
    return out


def flat_items(cat: dict) -> list:
    out = []
    for key, val in cat.items():
        if isinstance(val, list):
            for it in val:
                if isinstance(it, dict) and "name" in it:
                    out.append({**it, "_group": GROUP_NAMES.get(key, "")})
        elif isinstance(val, dict) and "name" in val:
            out.append({**val, "_group": GROUP_NAMES.get(key, "")})
    return out


def price_info(it: dict):
    """(цена для записи, подпись цены)"""
    if isinstance(it.get("price"), (int, float)):
        v = int(it["price"])
        return v, money(v)
    if "price_min" in it and "price_max" in it:
        lo, hi = int(it["price_min"]), int(it["price_max"])
        return lo, f"{money(lo)[:-2]}–{money(hi)}"
    for k in ("price_from", "single_price", "discount_from_price", "min_procedure_price"):
        if isinstance(it.get(k), (int, float)):
            v = int(it[k])
            return v, "от " + money(v)
    return 0, "по запросу"


def get_cat(ci: int):
    cs = categories()
    if 0 <= ci < len(cs):
        key, name = cs[ci]
        return key, name, flat_items(load_services()[key])
    return None, None, []


def price_text(ci: int) -> str:
    key, name, items = get_cat(ci)
    if not key:
        return "Категория не найдена."
    lines = [f"💰 <b>{esc(name)}</b>"]
    note = load_services()[key].get("note")
    if note:
        lines.append(f"<i>{esc(note)}</i>")
    group = None
    for it in items:
        if it["_group"] != group:
            group = it["_group"]
            if group:
                lines.append(f"\n<b>{esc(group)}</b>")
        lines.append(f"• {esc(it['name'].strip())} — {price_info(it)[1]}")
    return "\n".join(lines)


def split_text(text: str, limit: int = 3800) -> list:
    parts, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit and cur:
            parts.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        parts.append(cur)
    return parts


# ============================ РАСПИСАНИЕ / СЛОТЫ ============================
def slot_times(d: date) -> list:
    out = []
    t = datetime(d.year, d.month, d.day, WORK_START, 0)
    end = datetime(d.year, d.month, d.day, 0, 0) + timedelta(hours=WORK_END)
    while t + timedelta(minutes=SLOT_MIN) <= end:
        out.append(t)
        t += timedelta(minutes=SLOT_MIN)
    return out


def booked_counter(d1: date, d2: date, exclude_id: Optional[int] = None) -> Counter:
    rows = q("SELECT dt, COUNT(*) c FROM appointments WHERE status='confirmed' AND dt>=? AND dt<? AND id!=? GROUP BY dt",
             (d1.isoformat(), (d2 + timedelta(days=1)).isoformat(), exclude_id or -1))
    return Counter({r["dt"]: r["c"] for r in rows})


def closed_set(d1: date, d2: date) -> set:
    return {r["day"] for r in q("SELECT day FROM closed_days WHERE day>=? AND day<=?", (d1.isoformat(), d2.isoformat()))}


def free_slots(d: date, counter: Counter, closed: set) -> list:
    if d.isoformat() in closed:
        return []
    limit = now() + timedelta(minutes=MIN_LEAD_MIN)
    return [t for t in slot_times(d) if t >= limit and counter.get(iso(t), 0) < CAPACITY]


def day_free_slots(d: date, exclude_id: Optional[int] = None) -> list:
    return free_slots(d, booked_counter(d, d, exclude_id), closed_set(d, d))


def sent_on_create(dt: datetime, created: datetime) -> list:
    """Напоминания, время которых уже прошло к моменту записи — считаем отправленными."""
    return [k for k, off in OFFSETS if created >= dt - off]


def active_count(uid: int) -> int:
    return q1("SELECT COUNT(*) c FROM appointments WHERE user_id=? AND status='confirmed' AND dt>=?",
              (uid, iso(now())))["c"]


def next_appt(uid: int):
    return q1("SELECT * FROM appointments WHERE user_id=? AND status='confirmed' AND dt>=? ORDER BY dt LIMIT 1",
              (uid, iso(now() - timedelta(hours=1))))


# ============================ КЛАВИАТУРЫ ============================
def btn(text: str, cb: Optional[str] = None, url: Optional[str] = None) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, url=url) if url else InlineKeyboardButton(text=text, callback_data=cb)


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


def main_menu_kb(uid: int) -> InlineKeyboardMarkup:
    rows = [
        [btn("📅 Записаться", "m:book"), btn("📋 Мои записи", "m:my")],
        [btn("💰 Прайс", "m:price"), btn("🔥 Акции", "m:promo")],
        [btn("📍 Контакты", "m:contacts"), btn("👤 Профиль", "m:profile")],
    ]
    if uid in ADMINS:
        rows.append([btn("🛠 Админ-панель", "adm:home")])
    return kb(*rows)


HOME_BTN = btn("🏠 Меню", "m:home")


def home_text(uid: int) -> str:
    t = f"🌸 <b>{esc(SALON)}</b> — мастерская красоты\n\nВыберите действие:"
    nxt = next_appt(uid)
    if nxt:
        t += f"\n\n📌 Ближайшая запись: <b>{esc(nxt['service_name'])}</b>\n{fmt_dt(nxt['dt'])}"
    return t


async def show(ev, text: str, markup: Optional[InlineKeyboardMarkup] = None):
    """Редактирует сообщение с кнопкой (или отправляет новое, если редактировать нельзя)."""
    if isinstance(ev, CallbackQuery):
        try:
            await ev.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
            await ev.message.answer(text, reply_markup=markup)
    else:
        await ev.answer(text, reply_markup=markup)


def build_calendar(mode: str, y: int, m: int, cells: dict, back_cb: str, can_prev: bool, can_next: bool):
    """cells: {date: (подпись, можно_нажать)}"""
    py, pm = (y, m - 1) if m > 1 else (y - 1, 12)
    ny, nm = (y, m + 1) if m < 12 else (y + 1, 1)
    rows = [[
        btn("◀️", f"cal:{mode}:{py}{pm:02d}") if can_prev else btn(" ", "noop"),
        btn(f"{MONTHS[m - 1]} {y}", "noop"),
        btn("▶️", f"cal:{mode}:{ny}{nm:02d}") if can_next else btn(" ", "noop"),
    ], [btn(w, "noop") for w in WD]]
    for week in calendar.monthcalendar(y, m):
        row = []
        for day in week:
            if day == 0:
                row.append(btn(" ", "noop"))
                continue
            label, ok = cells.get(date(y, m, day), (str(day), False))
            row.append(btn(label, f"d:{mode}:{y}{m:02d}{day:02d}") if ok else btn("·", "noop"))
        rows.append(row)
    rows.append([btn("⬅️ Назад", back_cb)])
    return kb(*rows)


# ============================ СОСТОЯНИЯ ============================
class Reg(StatesGroup):
    phone = State()


class Adm(StatesGroup):
    bc_text = State()
    promo_title = State()
    promo_text = State()
    msg_client = State()


# ============================ УВЕДОМЛЕНИЯ ============================
async def notify_admins(bot: Bot, text: str, markup: Optional[InlineKeyboardMarkup] = None):
    for aid in ADMINS:
        try:
            await bot.send_message(aid, text, reply_markup=markup)
        except Exception as e:
            log.warning("notify admin %s: %s", aid, e)


async def safe_send(bot: Bot, uid: int, text: str, markup: Optional[InlineKeyboardMarkup] = None) -> bool:
    try:
        await bot.send_message(uid, text, reply_markup=markup)
        return True
    except TelegramForbiddenError:
        ex("UPDATE users SET unreachable=1 WHERE tg_id=?", (uid,))
    except Exception as e:
        log.warning("send to %s: %s", uid, e)
    return False


def appt_card(a, admin: bool = False) -> str:
    t = [f"📋 <b>Запись #{a['id']}</b>"]
    if admin:
        who = user_link(a["user_id"], a["first_name"])
        if a["username"]:
            who += f" (@{esc(a['username'])})"
        t.append(f"👤 {who}")
        if a["phone"]:
            t.append(f"📞 {esc(a['phone'])}")
    t += [f"💆 {esc(a['service_name'])}", f"📅 {fmt_dt(a['dt'])}", f"💰 {money(a['price'])}",
          f"Статус: {STATUS_LABEL.get(a['status'], a['status'])}"]
    if a["status"] == "confirmed":
        t.append("Визит подтверждён клиентом ✅" if a["client_confirmed"] else "Клиент пока не подтвердил визит")
    if a["rating"]:
        t.append(f"Оценка: {'⭐' * a['rating']}")
    return "\n".join(t)


# ============================ MIDDLEWARE ============================
class Gate(BaseMiddleware):
    """Быстрый ответ на callback, проверка регистрации и блокировки."""

    async def __call__(self, handler, event, data):
        u = event.from_user
        if u is None:
            return
        if isinstance(event, CallbackQuery):
            try:
                await event.answer()
            except Exception:
                pass
        row = get_user(u.id)
        if row is None and u.id in ADMINS:
            row = create_user(u)
        if row is not None and row["blocked"] and u.id not in ADMINS:
            await self._reply(event, "⛔ Доступ ограничен. Обратитесь к администратору.")
            return
        if row is None:
            ok = isinstance(event, Message) and event.text and event.text.startswith("/start")
            if not ok and isinstance(event, Message):
                state: FSMContext = data.get("state")
                ok = bool(state and await state.get_state() == Reg.phone.state)
            if not ok:
                await self._reply(event, "Нажмите /start, чтобы начать 🌸")
                return
        else:
            if row["unreachable"] or (u.username or "") != row["username"] or (u.first_name or "") != row["first_name"]:
                ex("UPDATE users SET unreachable=0, username=?, first_name=? WHERE tg_id=?",
                   (u.username or "", u.first_name or "", u.id))
        return await handler(event, data)

    @staticmethod
    async def _reply(event, text):
        try:
            if isinstance(event, CallbackQuery):
                await event.message.answer(text)
            else:
                await event.answer(text)
        except Exception:
            pass


# ============================ КЛИЕНТ: РЕГИСТРАЦИЯ И МЕНЮ ============================
r = Router()


def contact_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Поделиться номером", request_contact=True)]],
                               resize_keyboard=True, one_time_keyboard=True)


@r.message(CommandStart())
async def cmd_start(m: Message, state: FSMContext):
    await state.clear()
    if get_user(m.from_user.id) is None:
        await m.answer(f"👋 Добро пожаловать в мастерскую <b>{esc(SALON)}</b>!\n\n"
                       "Для записи нам понадобится ваш номер телефона — нажмите кнопку ниже 👇",
                       reply_markup=contact_kb())
        await state.set_state(Reg.phone)
        return
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb(m.from_user.id))


@r.message(Command("menu"))
async def cmd_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb(m.from_user.id))


@r.message(Command("cancel"))
async def cmd_cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Действие отменено.", reply_markup=ReplyKeyboardRemove())
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb(m.from_user.id))


@r.message(Reg.phone, F.contact)
async def reg_contact(m: Message, state: FSMContext):
    c = m.contact
    if c.user_id != m.from_user.id:
        await m.answer("Пожалуйста, отправьте <b>свой</b> номер — кнопкой ниже 👇", reply_markup=contact_kb())
        return
    phone = c.phone_number if c.phone_number.startswith("+") else "+" + c.phone_number
    create_user(m.from_user, phone)
    await state.clear()
    await m.answer("✅ Регистрация завершена!", reply_markup=ReplyKeyboardRemove())
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb(m.from_user.id))
    await notify_admins(m.bot, f"🆕 Новый клиент: {user_link(m.from_user.id, m.from_user.first_name)} · {esc(phone)}")


@r.message(Reg.phone)
async def reg_wrong(m: Message):
    await m.answer("Нажмите кнопку «📱 Поделиться номером» под полем ввода 👇", reply_markup=contact_kb())


@r.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    return


@r.callback_query(F.data == "m:home")
async def menu_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, home_text(cb.from_user.id), main_menu_kb(cb.from_user.id))


# ============================ КЛИЕНТ: ПРАЙС ============================
@r.callback_query(F.data == "m:price")
async def price_cats(cb: CallbackQuery):
    rows = [[btn(n, f"pr:{i}")] for i, (_, n) in enumerate(categories())]
    rows.append([HOME_BTN])
    await show(cb, "💰 <b>Прайс-лист</b>\nВыберите раздел:", kb(*rows))


@r.callback_query(F.data.startswith("pr:"))
async def price_show(cb: CallbackQuery):
    ci = int(cb.data.split(":")[1])
    parts = split_text(price_text(ci))
    nav = kb([btn("📅 Записаться", "m:book")], [btn("⬅️ К разделам", "m:price"), HOME_BTN])
    if len(parts) == 1:
        await show(cb, parts[0], nav)
        return
    await show(cb, parts[0])
    for p in parts[1:-1]:
        await cb.message.answer(p)
    await cb.message.answer(parts[-1], reply_markup=nav)


# ============================ КЛИЕНТ: ЗАПИСЬ ============================
PAGE = 8


@r.callback_query(F.data == "m:book")
async def book_cats(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    rows = [[btn(n, f"cp:{i}:0")] for i, (_, n) in enumerate(categories())]
    rows.append([HOME_BTN])
    await show(cb, "💆 <b>Запись на сеанс</b>\nВыберите категорию услуг:", kb(*rows))


@r.callback_query(F.data.startswith("cp:"))
async def book_services(cb: CallbackQuery):
    _, ci, page = cb.data.split(":")
    ci, page = int(ci), int(page)
    key, name, items = get_cat(ci)
    if not key:
        await show(cb, "Категория не найдена.", kb([btn("⬅️ Назад", "m:book")]))
        return
    pages = max(1, (len(items) + PAGE - 1) // PAGE)
    page = min(max(page, 0), pages - 1)
    rows = []
    for idx in range(page * PAGE, min(len(items), (page + 1) * PAGE)):
        it = items[idx]
        v, label = price_info(it)
        rows.append([btn(f"{it['name'].strip()} — {label}", f"s:{ci}:{idx}")])
    if pages > 1:
        rows.append([btn("◀️" if page > 0 else " ", f"cp:{ci}:{page - 1}" if page > 0 else "noop"),
                     btn(f"{page + 1}/{pages}", "noop"),
                     btn("▶️" if page < pages - 1 else " ", f"cp:{ci}:{page + 1}" if page < pages - 1 else "noop")])
    rows.append([btn("⬅️ Назад", "m:book")])
    await show(cb, f"💅 <b>{esc(name)}</b>\nВыберите услугу:", kb(*rows))


@r.callback_query(F.data.startswith("s:"))
async def book_pick_service(cb: CallbackQuery, state: FSMContext):
    _, ci, si = cb.data.split(":")
    key, cname, items = get_cat(int(ci))
    if not key or not (0 <= int(si) < len(items)):
        await show(cb, "Услуга не найдена.", kb([btn("⬅️ Назад", "m:book")]))
        return
    it = items[int(si)]
    price, _ = price_info(it)
    await state.update_data(svc=it["name"].strip(), cat=cname, price=price, svc_label=price_info(it)[1])
    await step_calendar(cb, state, "b")


async def step_calendar(ev, state: FSMContext, mode: str, ym: Optional[str] = None):
    data = await state.get_data()
    today = now().date()
    y, m = (int(ym[:4]), int(ym[4:6])) if ym else (today.year, today.month)
    first, last = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    admin_mode = mode in ("a", "x")
    if mode == "b" and "svc" not in data:
        await show(ev, "Сессия устарела. Начните запись заново.", kb([btn("📅 Записаться", "m:book")]))
        return
    if mode in ("r", "m") and "rs_id" not in data:
        await show(ev, "Сессия устарела.", kb([HOME_BTN]))
        return
    cells = {}
    if mode in ("b", "r", "m"):
        exclude = data.get("rs_id") if mode in ("r", "m") else None
        counter, closed = booked_counter(first, last, exclude), closed_set(first, last)
        for d in (date(y, m, i) for i in range(1, last.day + 1)):
            if today <= d <= today + timedelta(days=HORIZON_DAYS) and free_slots(d, counter, closed):
                cells[d] = (str(d.day), True)
    elif mode == "a":
        rows = q("SELECT substr(dt,1,10) d, COUNT(*) c FROM appointments WHERE status='confirmed' AND dt>=? AND dt<? GROUP BY d",
                 (first.isoformat(), (last + timedelta(days=1)).isoformat()))
        cnt = {x["d"]: x["c"] for x in rows}
        for i in range(1, last.day + 1):
            d = date(y, m, i)
            cells[d] = (f"{i}•" if cnt.get(d.isoformat()) else str(i), True)
    else:  # x — закрытие дней
        closed = closed_set(first, last)
        for i in range(1, last.day + 1):
            d = date(y, m, i)
            if d >= today:
                cells[d] = ("🚫" if d.isoformat() in closed else str(i), True)
    back = {"b": "m:book", "r": f"ap:{data.get('rs_id')}", "m": f"adm:ap:{data.get('rs_id')}",
            "a": "adm:sch", "x": "adm:home"}[mode]
    horizon_month = today + timedelta(days=365 if admin_mode else HORIZON_DAYS)
    can_prev = (y, m) > ((today.year, today.month) if mode != "a" else (today.year - 1, today.month))
    can_next = date(y, m, 1) < date(horizon_month.year, horizon_month.month, 1)
    head = {
        "b": f"💆 <b>{esc(data.get('svc', ''))}</b> — {data.get('svc_label', '')}\n\n📅 Выберите дату:",
        "r": "🔄 <b>Перенос записи</b>\nВыберите новую дату:",
        "m": "🔄 <b>Перенос записи клиента</b>\nВыберите новую дату:",
        "a": "📆 <b>Расписание</b>\nВыберите день (• — есть записи):",
        "x": "🚫 <b>Закрытие дней</b>\nНажмите на день, чтобы закрыть/открыть его для записи. 🚫 — день закрыт.",
    }[mode]
    await show(ev, head, build_calendar(mode, y, m, cells, back, can_prev, can_next))


@r.callback_query(F.data.startswith("cal:"))
async def cal_nav(cb: CallbackQuery, state: FSMContext):
    _, mode, ym = cb.data.split(":")
    if mode in ("a", "x") and cb.from_user.id not in ADMINS:
        return
    await step_calendar(cb, state, mode, ym)


@r.callback_query(F.data.startswith("d:"))
async def pick_day(cb: CallbackQuery, state: FSMContext):
    _, mode, ds = cb.data.split(":")
    if mode in ("a", "x") and cb.from_user.id not in ADMINS:
        return
    d = datetime.strptime(ds, "%Y%m%d").date()
    if mode == "a":
        await admin_day(cb, d)
        return
    if mode == "x":
        if d.isoformat() in closed_set(d, d):
            ex("DELETE FROM closed_days WHERE day=?", (d.isoformat(),))
        else:
            ex("INSERT OR IGNORE INTO closed_days(day) VALUES(?)", (d.isoformat(),))
        await step_calendar(cb, state, "x", ds[:6])
        return
    data = await state.get_data()
    slots = day_free_slots(d, data.get("rs_id") if mode in ("r", "m") else None)
    if not slots:
        await show(cb, "😔 На этот день свободного времени уже нет. Выберите другой день.",
                   kb([btn("📆 К календарю", f"cal:{mode}:{ds[:6]}")]))
        return
    rows, row = [], []
    for t in slots:
        row.append(btn(t.strftime("%H:%M"), f"t:{mode}:{ds}:{t.strftime('%H%M')}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([btn("⬅️ К календарю", f"cal:{mode}:{ds[:6]}")])
    await show(cb, f"📅 <b>{fmt_date(d)}</b>\n🕐 Выберите время:", kb(*rows))


@r.callback_query(F.data.startswith("t:"))
async def pick_time(cb: CallbackQuery, state: FSMContext):
    _, mode, ds, hm = cb.data.split(":")
    d = datetime.strptime(ds, "%Y%m%d").date()
    dt = datetime(d.year, d.month, d.day, int(hm[:2]), int(hm[2:]))
    data = await state.get_data()
    if mode == "b" and "svc" not in data or mode in ("r", "m") and "rs_id" not in data:
        await show(cb, "Сессия устарела. Начните заново.", kb([HOME_BTN]))
        return
    if dt not in day_free_slots(d, data.get("rs_id") if mode in ("r", "m") else None):
        await show(cb, "😔 Это время только что заняли. Выберите другое.", kb([btn("🕐 Другое время", f"d:{mode}:{ds}")]))
        return
    await state.update_data(dt=iso(dt))
    if mode == "b":
        text = (f"📝 <b>Подтверждение записи</b>\n\n💆 {esc(data['svc'])}\n📅 {fmt_dt(dt)}\n"
                f"💰 {data.get('svc_label')}\n📍 {esc(ADDRESS)}\n\nВсё верно?")
    else:
        a = get_appt(data["rs_id"])
        text = (f"🔄 <b>Перенос записи</b>\n\n💆 {esc(a['service_name'])}\n"
                f"Было: {fmt_dt(a['dt'])}\nСтанет: <b>{fmt_dt(dt)}</b>\n\nПодтвердить?")
    await show(cb, text, kb([btn("✅ Подтвердить", f"ok:{mode}")], [btn("⬅️ Другое время", f"d:{mode}:{ds}")]))


@r.callback_query(F.data == "ok:b")
async def confirm_booking(cb: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    uid = cb.from_user.id
    if "svc" not in data or "dt" not in data:
        await show(cb, "Сессия устарела. Начните запись заново.", kb([btn("📅 Записаться", "m:book")]))
        return
    dt = datetime.fromisoformat(data["dt"])
    # проверки и вставка — без await между ними, поэтому слот не «уедет»
    if active_count(uid) >= MAX_ACTIVE:
        await show(cb, f"У вас уже {MAX_ACTIVE} активных записей. Отмените или дождитесь одной из них.",
                   kb([btn("📋 Мои записи", "m:my")]))
        return
    if dt not in day_free_slots(dt.date()):
        await show(cb, "😔 Это время только что заняли. Выберите другое.",
                   kb([btn("🕐 Другое время", f"d:b:{dt.strftime('%Y%m%d')}")]))
        return
    if q1("SELECT 1 FROM appointments WHERE user_id=? AND status='confirmed' AND dt=?", (uid, iso(dt))):
        await show(cb, "У вас уже есть запись на это время.", kb([btn("📋 Мои записи", "m:my")]))
        return
    cur = ex("INSERT INTO appointments(user_id,service_name,category,price,dt,status,created_at,reminders) "
             "VALUES(?,?,?,?,?,'confirmed',?,?)",
             (uid, data["svc"], data.get("cat", ""), data.get("price", 0), iso(dt),
              now().isoformat(timespec="seconds"), json.dumps(sent_on_create(dt, now()))))
    aid = cur.lastrowid
    await state.clear()
    await show(cb, f"🎉 <b>Вы записаны!</b>\n\n💆 {esc(data['svc'])}\n📅 {fmt_dt(dt)}\n💰 {data.get('svc_label')}\n"
                   f"📍 {esc(ADDRESS)}\n\nМы напомним о визите заранее 🔔",
               kb([btn("📋 Мои записи", "m:my")], [HOME_BTN]))
    u = get_user(uid)
    await notify_admins(bot, f"🆕 <b>Новая запись #{aid}</b>\n👤 {user_link(uid, u['first_name'])} · {esc(u['phone'])}\n"
                             f"💆 {esc(data['svc'])}\n📅 {fmt_dt(dt)}",
                        kb([btn("📋 Открыть", f"adm:ap:{aid}")]))


# ============================ КЛИЕНТ: МОИ ЗАПИСИ ============================
@r.callback_query(F.data == "m:my")
async def my_appts(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    rows = q("SELECT * FROM appointments WHERE user_id=? AND status='confirmed' AND dt>=? ORDER BY dt LIMIT 10",
             (cb.from_user.id, iso(now() - timedelta(hours=1))))
    if not rows:
        await show(cb, "📭 У вас пока нет активных записей.",
                   kb([btn("📅 Записаться", "m:book")], [btn("🕘 История", "m:hist"), HOME_BTN]))
        return
    btns = [[btn(f"📅 {datetime.fromisoformat(a['dt']).strftime('%d.%m %H:%M')} · {a['service_name'][:30]}", f"ap:{a['id']}")]
            for a in rows]
    btns.append([btn("🕘 История", "m:hist"), HOME_BTN])
    await show(cb, "📋 <b>Ваши записи</b>\nНажмите на запись, чтобы перенести или отменить:", kb(*btns))


def own_appt(cb: CallbackQuery, aid: int):
    a = get_appt(aid)
    if not a or (a["user_id"] != cb.from_user.id and cb.from_user.id not in ADMINS):
        return None
    return a


@r.callback_query(F.data.startswith("ap:"))
async def appt_detail(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    a = own_appt(cb, int(cb.data.split(":")[1]))
    if not a:
        await show(cb, "Запись не найдена.", kb([HOME_BTN]))
        return
    rows = []
    if a["status"] == "confirmed" and datetime.fromisoformat(a["dt"]) > now():
        if not a["client_confirmed"]:
            rows.append([btn("✅ Приду", f"ay:{a['id']}")])
        rows.append([btn("🔄 Перенести", f"ar:{a['id']}"), btn("❌ Отменить", f"ac:{a['id']}")])
    rows.append([btn("⬅️ Мои записи", "m:my")])
    await show(cb, appt_card(a), kb(*rows))


@r.callback_query(F.data.startswith("ay:"))
async def appt_confirm_visit(cb: CallbackQuery, state: FSMContext, bot: Bot):
    a = own_appt(cb, int(cb.data.split(":")[1]))
    if not a or a["status"] != "confirmed":
        return
    ex("UPDATE appointments SET client_confirmed=1 WHERE id=?", (a["id"],))
    await show(cb, "🙏 Спасибо, что подтвердили! Ждём вас.\n\n" + appt_card(get_appt(a["id"])),
               kb([btn("🔄 Перенести", f"ar:{a['id']}"), btn("❌ Отменить", f"ac:{a['id']}")], [HOME_BTN]))
    await notify_admins(bot, f"✅ Клиент {user_link(a['user_id'], a['first_name'])} подтвердил визит: "
                             f"{esc(a['service_name'])}, {fmt_dt(a['dt'])}")


@r.callback_query(F.data.startswith("ac:"))
async def appt_cancel_ask(cb: CallbackQuery):
    a = own_appt(cb, int(cb.data.split(":")[1]))
    if not a:
        return
    await show(cb, f"❓ Отменить запись?\n\n💆 {esc(a['service_name'])}\n📅 {fmt_dt(a['dt'])}",
               kb([btn("Да, отменить", f"acy:{a['id']}")], [btn("Нет, оставить", f"ap:{a['id']}")]))


@r.callback_query(F.data.startswith("acy:"))
async def appt_cancel(cb: CallbackQuery, bot: Bot):
    a = own_appt(cb, int(cb.data.split(":")[1]))
    if not a or a["status"] != "confirmed":
        await show(cb, "Запись уже неактивна.", kb([HOME_BTN]))
        return
    ex("UPDATE appointments SET status='cancelled', cancelled_by='client' WHERE id=?", (a["id"],))
    await show(cb, "❌ Запись отменена. Будем рады видеть вас снова!",
               kb([btn("📅 Записаться заново", "m:book")], [HOME_BTN]))
    await notify_admins(bot, f"❌ Клиент {user_link(a['user_id'], a['first_name'])} отменил запись #{a['id']}: "
                             f"{esc(a['service_name'])}, {fmt_dt(a['dt'])}")


@r.callback_query(F.data.startswith("ar:"))
async def appt_move(cb: CallbackQuery, state: FSMContext):
    a = own_appt(cb, int(cb.data.split(":")[1]))
    if not a or a["status"] != "confirmed":
        return
    await state.clear()
    await state.update_data(rs_id=a["id"])
    await step_calendar(cb, state, "r")


async def apply_move(cb: CallbackQuery, state: FSMContext, bot: Bot, by_admin: bool):
    data = await state.get_data()
    a = get_appt(data.get("rs_id", -1))
    if not a or "dt" not in data or a["status"] != "confirmed":
        await show(cb, "Сессия устарела.", kb([HOME_BTN]))
        return
    dt = datetime.fromisoformat(data["dt"])
    if dt not in day_free_slots(dt.date(), a["id"]):
        await show(cb, "😔 Это время только что заняли.", kb([btn("🕐 Другое время", f"d:{'m' if by_admin else 'r'}:{dt.strftime('%Y%m%d')}")]))
        return
    old = a["dt"]
    ex("UPDATE appointments SET dt=?, reminders=?, client_confirmed=0 WHERE id=?",
       (iso(dt), json.dumps(sent_on_create(dt, now())), a["id"]))
    await state.clear()
    if by_admin:
        await show(cb, f"✅ Запись перенесена на {fmt_dt(dt)}. Клиент уведомлён.", kb([btn("📋 Запись", f"adm:ap:{a['id']}")]))
        await safe_send(bot, a["user_id"], f"🔄 Мастерская перенесла вашу запись.\n\n💆 {esc(a['service_name'])}\n"
                                           f"Было: {fmt_dt(old)}\nТеперь: <b>{fmt_dt(dt)}</b>",
                        kb([btn("📋 Мои записи", "m:my")]))
    else:
        await show(cb, f"✅ Запись перенесена на <b>{fmt_dt(dt)}</b>.", kb([btn("📋 Мои записи", "m:my")], [HOME_BTN]))
        await notify_admins(bot, f"🔄 Клиент {user_link(a['user_id'], a['first_name'])} перенёс запись #{a['id']}\n"
                                 f"💆 {esc(a['service_name'])}\nБыло: {fmt_dt(old)}\nТеперь: {fmt_dt(dt)}",
                            kb([btn("📋 Открыть", f"adm:ap:{a['id']}")]))


@r.callback_query(F.data == "ok:r")
async def confirm_move_client(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await apply_move(cb, state, bot, False)


@r.callback_query(F.data == "ok:m")
async def confirm_move_admin(cb: CallbackQuery, state: FSMContext, bot: Bot):
    if cb.from_user.id in ADMINS:
        await apply_move(cb, state, bot, True)


@r.callback_query(F.data == "m:hist")
async def history(cb: CallbackQuery):
    rows = q("SELECT * FROM appointments WHERE user_id=? AND (status IN ('done','no_show','cancelled') "
             "OR dt<?) ORDER BY dt DESC LIMIT 10", (cb.from_user.id, iso(now())))
    if not rows:
        await show(cb, "🕘 История пока пуста.", kb([btn("⬅️ Профиль", "m:profile")]))
        return
    lines, btns = ["🕘 <b>История записей</b>\n"], []
    for a in rows:
        lines.append(f"{STATUS_LABEL.get(a['status'], a['status']).split()[0]} {datetime.fromisoformat(a['dt']).strftime('%d.%m.%Y')} — {esc(a['service_name'])}")
        if a["status"] == "done" and len(btns) < 4:
            btns.append([btn(f"🔁 Повторить: {a['service_name'][:32]}", f"again:{a['id']}")])
    btns.append([btn("⬅️ Профиль", "m:profile")])
    await show(cb, "\n".join(lines), kb(*btns))


@r.callback_query(F.data.startswith("again:"))
async def again(cb: CallbackQuery, state: FSMContext):
    a = own_appt(cb, int(cb.data.split(":")[1]))
    if not a:
        return
    await state.clear()
    await state.update_data(svc=a["service_name"], cat=a["category"], price=a["price"], svc_label=money(a["price"]))
    await step_calendar(cb, state, "b")


@r.callback_query(F.data.startswith("rate:"))
async def rate(cb: CallbackQuery, bot: Bot):
    _, aid, n = cb.data.split(":")
    a = own_appt(cb, int(aid))
    n = int(n)
    if not a or not 1 <= n <= 5:
        return
    ex("UPDATE appointments SET rating=? WHERE id=?", (n, a["id"]))
    await show(cb, "💛 Спасибо за оценку!" if n >= 4 else "Спасибо за честность. Мы обязательно разберёмся 🙏")
    if n <= 3:
        await notify_admins(bot, f"⚠️ Низкая оценка {'⭐' * n} от {user_link(a['user_id'], a['first_name'])}\n"
                                 f"💆 {esc(a['service_name'])}, {fmt_dt(a['dt'])}",
                            kb([btn("👤 Клиент", f"adm:u:{a['user_id']}")]))


# ============================ КЛИЕНТ: АКЦИИ / КОНТАКТЫ / ПРОФИЛЬ ============================
def active_promos() -> list:
    today = now().date().isoformat()
    return q("SELECT * FROM promos WHERE active=1 AND (valid_until IS NULL OR valid_until>=?) ORDER BY id DESC", (today,))


def promo_text(p) -> str:
    t = f"🔥 <b>{esc(p['title'])}</b>\n\n{p['text']}"
    if p["valid_until"]:
        t += f"\n\n⏳ Действует до {datetime.fromisoformat(p['valid_until']).strftime('%d.%m.%Y')}"
    return t


@r.callback_query(F.data == "m:promo")
async def promos(cb: CallbackQuery):
    items = [promo_text(p) for p in active_promos()]
    legacy = load_services().get("promo", {})
    for v in legacy.values() if isinstance(legacy, dict) else []:
        try:
            if v.get("note") and date.fromisoformat(v["valid_until"]) >= now().date():
                items.append(f"🔥 {esc(v['note'])}")
        except Exception:
            pass
    sub = get_user(cb.from_user.id)["promo_sub"]
    text = "🔥 <b>Акции и предложения</b>\n\n" + ("\n\n— — —\n\n".join(items) if items else "Сейчас активных акций нет — но скоро появятся!")
    await show(cb, text, kb([btn("📅 Записаться", "m:book")],
                            [btn("🔕 Отключить уведомления" if sub else "🔔 Получать акции", "sub:t:promo")],
                            [HOME_BTN]))


@r.callback_query(F.data == "m:contacts")
async def contacts(cb: CallbackQuery):
    text = (f"📍 <b>{esc(SALON)}</b> — мастерская красоты\n\n🏠 {esc(ADDRESS)}\n📞 {esc(PHONE)}\n"
            f"🕐 Ежедневно {WORK_START:02d}:00–{WORK_END:02d}:00 (по записи)")
    await show(cb, text, kb([btn("🗺 Как добраться", url=MAP_URL)],
                            [btn("💬 Написать мастеру", url=f"https://t.me/{MANAGER_TG}"),
                             btn("📢 Канал", url=f"https://t.me/{CHANNEL_TG}")],
                            [HOME_BTN]))


@r.callback_query(F.data == "m:profile")
async def profile(cb: CallbackQuery):
    u = get_user(cb.from_user.id)
    done = q1("SELECT COUNT(*) c FROM appointments WHERE user_id=? AND status='done'", (u["tg_id"],))["c"]
    text = (f"👤 <b>{esc(u['first_name'])}</b>\n📞 {esc(u['phone'] or '—')}\n"
            f"📅 Визитов: {done}\n📌 Активных записей: {active_count(u['tg_id'])}\n"
            f"🔔 Уведомления об акциях: {'включены' if u['promo_sub'] else 'выключены'}")
    await show(cb, text, kb([btn("🔕 Отключить акции" if u["promo_sub"] else "🔔 Включить акции", "sub:t:profile")],
                            [btn("🕘 История", "m:hist"), btn("📋 Мои записи", "m:my")], [HOME_BTN]))


@r.callback_query(F.data.startswith("sub:"))
async def sub_toggle(cb: CallbackQuery):
    parts = cb.data.split(":")
    uid = cb.from_user.id
    if parts[1] == "off":   # кнопка под рассылкой — не трогаем само сообщение акции
        ex("UPDATE users SET promo_sub=0 WHERE tg_id=?", (uid,))
        await cb.message.answer("🔕 Вы отписались от рассылок. Включить обратно можно в разделе «Профиль».",
                                reply_markup=kb([btn("👤 Профиль", "m:profile")]))
        return
    cur = get_user(uid)["promo_sub"]
    ex("UPDATE users SET promo_sub=? WHERE tg_id=?", (0 if cur else 1, uid))
    await (promos if parts[2] == "promo" else profile)(cb)


# ============================ АДМИН ============================
ar = Router()
ar.message.filter(F.from_user.id.in_(ADMINS))
ar.callback_query.filter(F.from_user.id.in_(ADMINS))

ADM_HOME = btn("🛠 Админ-панель", "adm:home")
APPT_JOIN = ("SELECT a.*, u.first_name, u.username, u.phone FROM appointments a "
             "LEFT JOIN users u ON u.tg_id=a.user_id ")


def admin_home_text() -> str:
    t = now().date()
    n = lambda d: q1("SELECT COUNT(*) c FROM appointments WHERE status IN ('confirmed','done') AND dt LIKE ?",
                     (d.isoformat() + "%",))["c"]
    up = q1("SELECT COUNT(*) c FROM appointments WHERE status='confirmed' AND dt>=?", (iso(now()),))["c"]
    users = q1("SELECT COUNT(*) c FROM users")["c"]
    return (f"🛠 <b>Админ-панель</b>\n\n📅 Сегодня записей: <b>{n(t)}</b>\n📅 Завтра: <b>{n(t + timedelta(days=1))}</b>\n"
            f"📌 Всего предстоящих: <b>{up}</b>\n👥 Клиентов: <b>{users}</b>")


def admin_home_kb() -> InlineKeyboardMarkup:
    return kb([btn("📅 Расписание", "adm:sch"), btn("📊 Статистика", "adm:stats")],
              [btn("📣 Рассылка", "adm:bc"), btn("🔥 Акции", "adm:promo")],
              [btn("👥 Клиенты", "adm:cl:0"), btn("🚫 Закрыть дни", "adm:close")],
              [HOME_BTN])


@ar.message(Command("admin"))
async def cmd_admin(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(admin_home_text(), reply_markup=admin_home_kb())


@ar.callback_query(F.data == "adm:home")
async def adm_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, admin_home_text(), admin_home_kb())


@ar.callback_query(F.data == "adm:close")
async def adm_close(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await step_calendar(cb, state, "x")


# ---------- расписание ----------
@ar.callback_query(F.data == "adm:sch")
async def adm_sch(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    t = now().date()
    await show(cb, "📅 <b>Расписание</b>\nЧто показать?",
               kb([btn("Сегодня", f"adm:day:{t:%Y%m%d}"), btn("Завтра", f"adm:day:{t + timedelta(days=1):%Y%m%d}")],
                  [btn("📆 Выбрать дату", f"cal:a:{t:%Y%m}")], [ADM_HOME]))


async def admin_day(ev, d: date):
    rows = q(APPT_JOIN + "WHERE a.dt>=? AND a.dt<? AND a.status!='cancelled' ORDER BY a.dt",
             (d.isoformat(), (d + timedelta(days=1)).isoformat()))
    closed = bool(closed_set(d, d))
    icon = {"confirmed": "🟢", "done": "✔️", "no_show": "🚫"}
    head = f"📅 <b>{fmt_date(d)}</b>" + ("  🔒 день закрыт" if closed else "")
    btns = [[btn(f"{icon.get(a['status'], '')} {a['dt'][11:16]} · {a['first_name']} · {a['service_name'][:22]}", f"adm:ap:{a['id']}")]
            for a in rows]
    btns.append([btn("◀️", f"adm:day:{d - timedelta(days=1):%Y%m%d}"), btn("📆", f"cal:a:{d:%Y%m}"),
                 btn("▶️", f"adm:day:{d + timedelta(days=1):%Y%m%d}")])
    btns.append([btn("⬅️ Назад", "adm:sch")])
    await show(ev, head + ("" if rows else "\n\nЗаписей нет."), kb(*btns))


@ar.callback_query(F.data.startswith("adm:day:"))
async def adm_day(cb: CallbackQuery):
    await admin_day(cb, datetime.strptime(cb.data.split(":")[2], "%Y%m%d").date())


@ar.callback_query(F.data.startswith("adm:ap:"))
async def adm_appt(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await render_appt(cb, int(cb.data.split(":")[2]))


async def render_appt(cb: CallbackQuery, aid: int):
    a = get_appt(aid)
    if not a:
        await show(cb, "Запись не найдена.", kb([ADM_HOME]))
        return
    rows = []
    if a["status"] == "confirmed":
        rows.append([btn("✔️ Выполнена", f"adm:done:{a['id']}"), btn("🚫 Не пришёл", f"adm:ns:{a['id']}")])
        rows.append([btn("🔄 Перенести", f"adm:mv:{a['id']}"), btn("❌ Отменить", f"adm:cx:{a['id']}")])
    elif a["status"] == "done":
        rows.append([btn("🚫 Не пришёл", f"adm:ns:{a['id']}")])
    rows.append([btn("✉️ Написать клиенту", f"adm:msg:{a['user_id']}"), btn("👤 Клиент", f"adm:u:{a['user_id']}")])
    rows.append([btn("⬅️ К дню", f"adm:day:{a['dt'][:10].replace('-', '')}")])
    await show(cb, appt_card(a, admin=True), kb(*rows))


@ar.callback_query(F.data.startswith("adm:done:") | F.data.startswith("adm:ns:"))
async def adm_set_status(cb: CallbackQuery, state: FSMContext):
    _, kind, aid = cb.data.split(":")
    ex("UPDATE appointments SET status=? WHERE id=? AND status IN ('confirmed','done','no_show')",
       ("done" if kind == "done" else "no_show", int(aid)))
    await render_appt(cb, int(aid))


@ar.callback_query(F.data.startswith("adm:cx:"))
async def adm_cancel_ask(cb: CallbackQuery):
    aid = cb.data.split(":")[2]
    await show(cb, "❓ Отменить запись? Клиент получит уведомление.",
               kb([btn("Да, отменить", f"adm:cxy:{aid}")], [btn("Нет", f"adm:ap:{aid}")]))


@ar.callback_query(F.data.startswith("adm:cxy:"))
async def adm_cancel(cb: CallbackQuery, bot: Bot):
    a = get_appt(int(cb.data.split(":")[2]))
    if not a or a["status"] != "confirmed":
        await show(cb, "Запись уже неактивна.", kb([ADM_HOME]))
        return
    ex("UPDATE appointments SET status='cancelled', cancelled_by='admin' WHERE id=?", (a["id"],))
    await show(cb, "❌ Запись отменена, клиент уведомлён.", kb([btn("⬅️ К дню", f"adm:day:{a['dt'][:10].replace('-', '')}")]))
    await safe_send(bot, a["user_id"], f"😔 К сожалению, мастерская отменила вашу запись:\n\n💆 {esc(a['service_name'])}\n"
                                       f"📅 {fmt_dt(a['dt'])}\n\nПриносим извинения! Выберите другое время:",
                    kb([btn("📅 Записаться", "m:book")], [btn("💬 Написать мастеру", url=f"https://t.me/{MANAGER_TG}")]))


@ar.callback_query(F.data.startswith("adm:mv:"))
async def adm_move(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.update_data(rs_id=int(cb.data.split(":")[2]))
    await step_calendar(cb, state, "m")


# ---------- сообщение клиенту ----------
@ar.callback_query(F.data.startswith("adm:msg:"))
async def adm_msg(cb: CallbackQuery, state: FSMContext):
    uid = int(cb.data.split(":")[2])
    u = get_user(uid)
    await state.set_state(Adm.msg_client)
    await state.update_data(target=uid)
    await show(cb, f"✉️ Напишите сообщение для клиента <b>{esc(u['first_name'] if u else uid)}</b> — я отправлю его от имени мастерской.",
               kb([btn("❌ Отмена", "adm:home")]))


@ar.message(Adm.msg_client, F.text)
async def adm_msg_send(m: Message, state: FSMContext, bot: Bot):
    uid = (await state.get_data()).get("target")
    ok = await safe_send(bot, uid, f"📩 <b>Сообщение от мастерской {esc(SALON)}:</b>\n\n{m.html_text}",
                         kb([btn("💬 Ответить", url=f"https://t.me/{MANAGER_TG}")], [btn("📅 Записаться", "m:book")]))
    await state.clear()
    await m.answer("✅ Отправлено." if ok else "⚠️ Не удалось доставить (клиент мог остановить бота).", reply_markup=kb([ADM_HOME]))


# ---------- клиенты ----------
@ar.callback_query(F.data.startswith("adm:cl:"))
async def adm_clients(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    page = int(cb.data.split(":")[2])
    total = q1("SELECT COUNT(*) c FROM users")["c"]
    pages = max(1, (total + 9) // 10)
    page = min(max(page, 0), pages - 1)
    rows = q("SELECT * FROM users ORDER BY registered_at DESC LIMIT 10 OFFSET ?", (page * 10,))
    btns = [[btn(f"{'🚫' if u['blocked'] else '👤'} {u['first_name']} · {u['phone']}", f"adm:u:{u['tg_id']}")] for u in rows]
    btns.append([btn("◀️" if page else " ", f"adm:cl:{page - 1}" if page else "noop"), btn(f"{page + 1}/{pages}", "noop"),
                 btn("▶️" if page < pages - 1 else " ", f"adm:cl:{page + 1}" if page < pages - 1 else "noop")])
    btns.append([ADM_HOME])
    await show(cb, f"👥 <b>Клиенты</b> — всего {total}", kb(*btns))


@ar.callback_query(F.data.startswith("adm:u:"))
async def adm_user(cb: CallbackQuery):
    await render_user(cb, int(cb.data.split(":")[2]))


async def render_user(cb: CallbackQuery, uid: int):
    u = get_user(uid)
    if not u:
        await show(cb, "Клиент не найден.", kb([ADM_HOME]))
        return
    c = lambda st: q1("SELECT COUNT(*) c FROM appointments WHERE user_id=? AND status=?", (uid, st))["c"]
    spent = q1("SELECT COALESCE(SUM(price),0) s FROM appointments WHERE user_id=? AND status='done'", (uid,))["s"]
    text = (f"👤 {user_link(uid, u['first_name'])}" + (f" (@{esc(u['username'])})" if u["username"] else "") +
            f"\n📞 {esc(u['phone'] or '—')}\n🗓 С нами с {u['registered_at'][:10]}\n"
            f"✔️ Визитов: {c('done')} · 🟢 Предстоит: {c('confirmed')} · ❌ Отмен: {c('cancelled')} · 🚫 Неявок: {c('no_show')}\n"
            f"💰 Принёс: {money(spent)}\n🔔 Акции: {'да' if u['promo_sub'] else 'нет'}"
            + ("\n⛔ <b>Заблокирован</b>" if u["blocked"] else ""))
    rows = [[btn("✉️ Написать", f"adm:msg:{uid}")]]
    if uid not in ADMINS:
        rows.append([btn("✅ Разблокировать", f"adm:unb:{uid}") if u["blocked"] else btn("🚫 Заблокировать", f"adm:blk:{uid}")])
    rows.append([btn("⬅️ К клиентам", "adm:cl:0")])
    await show(cb, text, kb(*rows))


@ar.callback_query(F.data.startswith("adm:blk:") | F.data.startswith("adm:unb:"))
async def adm_block(cb: CallbackQuery):
    _, kind, uid = cb.data.split(":")
    if int(uid) not in ADMINS:
        ex("UPDATE users SET blocked=? WHERE tg_id=?", (1 if kind == "blk" else 0, int(uid)))
    await render_user(cb, int(uid))


# ---------- статистика ----------
@ar.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery):
    month = now().strftime("%Y-%m")
    rows = {x["status"]: x for x in q("SELECT status, COUNT(*) c, COALESCE(SUM(price),0) s FROM appointments "
                                      "WHERE dt LIKE ? GROUP BY status", (month + "%",))}
    g = lambda st, f: rows[st][f] if st in rows else 0
    top = q("SELECT service_name, COUNT(*) c FROM appointments WHERE dt LIKE ? AND status IN ('confirmed','done') "
            "GROUP BY service_name ORDER BY c DESC LIMIT 5", (month + "%",))
    rating = q1("SELECT AVG(rating) a, COUNT(rating) n FROM appointments WHERE dt LIKE ? AND rating IS NOT NULL", (month + "%",))
    users = q1("SELECT COUNT(*) t, SUM(promo_sub) s, SUM(CASE WHEN registered_at LIKE ? THEN 1 ELSE 0 END) n FROM users", (month + "%",))
    text = (f"📊 <b>Статистика за {MONTHS[now().month - 1].lower()} {now().year}</b>\n\n"
            f"✔️ Выполнено: <b>{g('done', 'c')}</b> на {money(g('done', 's'))}\n"
            f"🟢 Ожидается: <b>{g('confirmed', 'c')}</b> на {money(g('confirmed', 's'))}\n"
            f"❌ Отменено: {g('cancelled', 'c')} · 🚫 Неявок: {g('no_show', 'c')}\n")
    if rating["n"]:
        text += f"⭐ Средняя оценка: <b>{rating['a']:.1f}</b> ({rating['n']})\n"
    if top:
        text += "\n🏆 <b>Популярные услуги:</b>\n" + "\n".join(f"{i}. {esc(t['service_name'])} — {t['c']}" for i, t in enumerate(top, 1)) + "\n"
    text += f"\n👥 Клиентов: {users['t']} (новых за месяц: {users['n'] or 0}) · подписаны на акции: {users['s'] or 0}"
    await show(cb, text, kb([ADM_HOME]))


# ---------- рассылки ----------
_tasks = set()
_broadcasting = False


def bc_markup() -> InlineKeyboardMarkup:
    return kb([btn("📅 Записаться", "m:book"), btn("🔥 Акции", "m:promo")], [btn("🔕 Отписаться от рассылок", "sub:off")])


async def send_payload(bot: Bot, chat_id: int, p: dict):
    if p.get("photo"):
        await bot.send_photo(chat_id, p["photo"], caption=p["text"] or None, reply_markup=bc_markup())
    else:
        await bot.send_message(chat_id, p["text"], reply_markup=bc_markup())


def audience_ids(kind: str, admin_id: int) -> list:
    base = "SELECT tg_id FROM users WHERE blocked=0 AND unreachable=0"
    if kind == "me":
        return [admin_id]
    if kind == "subs":
        return [x["tg_id"] for x in q(base + " AND promo_sub=1")]
    if kind == "all":
        return [x["tg_id"] for x in q(base)]
    if kind == "up":
        return [x["tg_id"] for x in q(base + " AND tg_id IN (SELECT user_id FROM appointments WHERE status='confirmed' AND dt>=?)",
                                      (iso(now()),))]
    return []


def audience_kb(admin_id: int) -> InlineKeyboardMarkup:
    n = lambda k: len(audience_ids(k, admin_id))
    return kb([btn("🧪 Тест — только мне", "adm:aud:me")],
              [btn(f"🔔 Подписчикам ({n('subs')})", "adm:aud:subs")],
              [btn(f"👥 Всем клиентам ({n('all')})", "adm:aud:all")],
              [btn(f"📅 С предстоящей записью ({n('up')})", "adm:aud:up")],
              [btn("✏️ Изменить текст", "adm:bc"), btn("❌ Отмена", "adm:home")])


@ar.callback_query(F.data == "adm:bc")
async def adm_bc(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(Adm.bc_text)
    await show(cb, "📣 <b>Рассылка</b>\n\nОтправьте сообщение для клиентов: <b>текст</b> или <b>фото с подписью</b>.\n"
                   "Работает форматирование Telegram (жирный, курсив, ссылки). Под сообщением автоматически появятся "
                   "кнопки «Записаться», «Акции» и «Отписаться».", kb([btn("❌ Отмена", "adm:home")]))


@ar.message(Adm.bc_text, F.text | F.photo)
async def adm_bc_got(m: Message, state: FSMContext, bot: Bot):
    text = m.html_text if (m.text or m.caption) else ""
    photo = m.photo[-1].file_id if m.photo else None
    if photo and len(text) > 1000:
        await m.answer("Подпись к фото — не длиннее 1000 символов. Сократите и отправьте снова.")
        return
    if len(text) > 3900:
        await m.answer("Слишком длинный текст (максимум 3900 символов). Сократите и отправьте снова.")
        return
    payload = {"text": text, "photo": photo}
    await state.set_state(None)
    await state.update_data(bc=payload)
    await m.answer("👀 <b>Предпросмотр</b> — так увидят клиенты:")
    await send_payload(bot, m.chat.id, payload)
    await m.answer("Кому отправить?", reply_markup=audience_kb(m.from_user.id))


@ar.message(Adm.bc_text)
async def adm_bc_wrong(m: Message):
    await m.answer("Отправьте текст или фото с подписью.")


@ar.callback_query(F.data.startswith("adm:aud:"))
async def adm_audience(cb: CallbackQuery, state: FSMContext, bot: Bot):
    kind = cb.data.split(":")[2]
    p = (await state.get_data()).get("bc")
    if not p:
        await show(cb, "Сообщение не найдено. Начните заново.", kb([btn("📣 Рассылка", "adm:bc")]))
        return
    if kind == "menu":
        await show(cb, "Кому отправить?", audience_kb(cb.from_user.id))
        return
    if kind == "me":
        await send_payload(bot, cb.from_user.id, p)
        await cb.message.answer("✅ Тест отправлен вам. Теперь можно отправлять клиентам.", reply_markup=audience_kb(cb.from_user.id))
        return
    n = len(audience_ids(kind, cb.from_user.id))
    if n == 0:
        await show(cb, "В этой группе пока нет получателей.", kb([btn("⬅️ Назад", "adm:aud:menu")]))
        return
    await show(cb, f"📣 Отправить сообщение <b>{n}</b> получателям?\nОтменить отправку будет нельзя.",
               kb([btn("✅ Да, отправить", f"adm:go:{kind}")], [btn("⬅️ Назад", "adm:aud:menu")]))


async def run_broadcast(bot: Bot, admin_id: int, ids: list, p: dict):
    global _broadcasting
    ok = fail = 0
    try:
        for uid in ids:
            for attempt in range(2):
                try:
                    await send_payload(bot, uid, p)
                    ok += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 1)
                except TelegramForbiddenError:
                    ex("UPDATE users SET unreachable=1 WHERE tg_id=?", (uid,))
                    fail += 1
                    break
                except Exception as e:
                    log.warning("broadcast to %s: %s", uid, e)
                    fail += 1
                    break
            await asyncio.sleep(0.05)
    finally:
        _broadcasting = False
    try:
        await bot.send_message(admin_id, f"✅ <b>Рассылка завершена</b>\nДоставлено: {ok}\nНе доставлено: {fail}",
                               reply_markup=kb([ADM_HOME]))
    except Exception:
        pass


@ar.callback_query(F.data.startswith("adm:go:"))
async def adm_go(cb: CallbackQuery, state: FSMContext, bot: Bot):
    global _broadcasting
    kind = cb.data.split(":")[2]
    p = (await state.get_data()).get("bc")
    if not p:
        await show(cb, "Сообщение не найдено. Начните заново.", kb([btn("📣 Рассылка", "adm:bc")]))
        return
    if _broadcasting:
        await show(cb, "⏳ Предыдущая рассылка ещё идёт. Дождитесь её завершения.", kb([ADM_HOME]))
        return
    ids = audience_ids(kind, cb.from_user.id)
    _broadcasting = True
    t = asyncio.create_task(run_broadcast(bot, cb.from_user.id, ids, p))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    await state.update_data(bc=None)
    await show(cb, f"🚀 Рассылка запущена: {len(ids)} получателей. Я сообщу, когда закончу.", kb([ADM_HOME]))


# ---------- акции ----------
@ar.callback_query(F.data == "adm:promo")
async def adm_promos(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    rows = active_promos()
    btns = [[btn(f"🔥 {p['title'][:40]}" + (f" · до {p['valid_until'][8:10]}.{p['valid_until'][5:7]}" if p["valid_until"] else ""),
                 f"adm:pv:{p['id']}")] for p in rows]
    btns += [[btn("➕ Новая акция", "adm:pnew")], [ADM_HOME]]
    await show(cb, "🔥 <b>Акции</b>\nАктивные акции видны клиентам в разделе «Акции».", kb(*btns))


@ar.callback_query(F.data.startswith("adm:pv:"))
async def adm_promo_view(cb: CallbackQuery):
    p = q1("SELECT * FROM promos WHERE id=?", (int(cb.data.split(":")[2]),))
    if not p:
        await show(cb, "Акция не найдена.", kb([btn("⬅️ Акции", "adm:promo")]))
        return
    await show(cb, promo_text(p), kb([btn("📣 Разослать", f"adm:psend:{p['id']}")],
                                    [btn("🗑 Завершить акцию", f"adm:poff:{p['id']}")], [btn("⬅️ Акции", "adm:promo")]))


@ar.callback_query(F.data.startswith("adm:poff:"))
async def adm_promo_off(cb: CallbackQuery, state: FSMContext):
    ex("UPDATE promos SET active=0 WHERE id=?", (int(cb.data.split(":")[2]),))
    await adm_promos(cb, state)


@ar.callback_query(F.data == "adm:pnew")
async def adm_promo_new(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(Adm.promo_title)
    await show(cb, "🔥 <b>Новая акция</b>\n\nШаг 1/3. Напишите <b>короткий заголовок</b> (например: «−20% на чистку лица»).",
               kb([btn("❌ Отмена", "adm:home")]))


@ar.message(Adm.promo_title, F.text)
async def adm_promo_title(m: Message, state: FSMContext):
    if len(m.text) > 100:
        await m.answer("Заголовок слишком длинный (до 100 символов). Сократите.")
        return
    await state.update_data(p_title=m.text.strip())
    await state.set_state(Adm.promo_text)
    await m.answer("Шаг 2/3. Напишите <b>описание акции</b>: что входит, условия, как записаться. "
                   "Можно с форматированием.", reply_markup=kb([btn("❌ Отмена", "adm:home")]))


@ar.message(Adm.promo_text, F.text)
async def adm_promo_text(m: Message, state: FSMContext):
    if len(m.html_text) > 3000:
        await m.answer("Слишком длинно (до 3000 символов). Сократите.")
        return
    await state.update_data(p_text=m.html_text)
    await state.set_state(None)
    await m.answer("Шаг 3/3. <b>Сколько действует акция?</b>",
                   reply_markup=kb([btn("7 дней", "adm:pexp:7"), btn("14 дней", "adm:pexp:14"), btn("30 дней", "adm:pexp:30")],
                                   [btn("Без срока", "adm:pexp:0")], [btn("❌ Отмена", "adm:home")]))


@ar.callback_query(F.data.startswith("adm:pexp:"))
async def adm_promo_save(cb: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    if "p_title" not in d or "p_text" not in d:
        await show(cb, "Сессия устарела. Начните заново.", kb([btn("➕ Новая акция", "adm:pnew")]))
        return
    days = int(cb.data.split(":")[2])
    until = (now().date() + timedelta(days=days)).isoformat() if days else None
    cur = ex("INSERT INTO promos(title,text,valid_until,active,created_at) VALUES(?,?,?,1,?)",
             (d["p_title"], d["p_text"], until, now().isoformat(timespec="seconds")))
    await state.clear()
    p = q1("SELECT * FROM promos WHERE id=?", (cur.lastrowid,))
    await show(cb, "✅ Акция создана и уже видна клиентам:\n\n" + promo_text(p),
               kb([btn("📣 Разослать клиентам", f"adm:psend:{p['id']}")], [ADM_HOME]))


@ar.callback_query(F.data.startswith("adm:psend:"))
async def adm_promo_send(cb: CallbackQuery, state: FSMContext, bot: Bot):
    p = q1("SELECT * FROM promos WHERE id=?", (int(cb.data.split(":")[2]),))
    if not p:
        return
    payload = {"text": promo_text(p), "photo": None}
    await state.clear()
    await state.update_data(bc=payload)
    await show(cb, "👀 <b>Предпросмотр</b> — так увидят клиенты:")
    await send_payload(bot, cb.from_user.id, payload)
    await cb.message.answer("Кому отправить?", reply_markup=audience_kb(cb.from_user.id))


# ============================ НАПОМИНАНИЯ ============================
def reminder_text(key: str, a, confirmed: bool) -> str:
    head = {"7d": "🔔 <b>Напоминание</b>\nЧерез неделю вас ждёт сеанс",
            "3d": "⏰ <b>Через 3 дня</b> — ваш сеанс",
            "1d": f"🌿 <b>Завтра</b> ждём вас в «{esc(SALON)}»",
            "2h": "✨ <b>Скоро встретимся!</b> Сеанс через пару часов"}[key]
    t = f"{head}\n\n💆 {esc(a['service_name'])}\n📅 {fmt_dt(a['dt'])}\n📍 {esc(ADDRESS)}"
    return t if confirmed else t + "\n\nПодтвердите, пожалуйста, визит 👇"


async def reminders_tick(bot: Bot):
    n = now()
    rows = q("SELECT a.*, u.first_name, u.unreachable FROM appointments a JOIN users u ON u.tg_id=a.user_id "
             "WHERE a.status='confirmed' AND a.dt>=?", (iso(n - timedelta(hours=12)),))
    for a in rows:
        dt = datetime.fromisoformat(a["dt"])
        sent = json.loads(a["reminders"] or "[]")
        if dt > n:
            due = [(k, off) for k, off in OFFSETS if n >= dt - off]
            if not due:
                continue
            key = min(due, key=lambda x: x[1])[0]
            if key in sent or (key != "2h" and not QUIET_TO <= n.hour < QUIET_FROM):
                continue
            if not a["unreachable"]:
                rows_kb = []
                if not a["client_confirmed"]:
                    rows_kb.append([btn("✅ Приду", f"ay:{a['id']}")])
                rows_kb.append([btn("🔄 Перенести", f"ar:{a['id']}"), btn("❌ Отменить", f"ac:{a['id']}")])
                await safe_send(bot, a["user_id"], reminder_text(key, a, bool(a["client_confirmed"])), kb(*rows_kb))
            sent = sorted(set(sent) | {k for k, _ in due})
            ex("UPDATE appointments SET reminders=? WHERE id=?", (json.dumps(sent), a["id"]))
        elif n >= dt + timedelta(hours=2):
            ex("UPDATE appointments SET status='done', reminders=? WHERE id=?",
               (json.dumps(sorted(set(sent) | {"fb"})), a["id"]))
            if "fb" not in sent and not a["unreachable"]:
                await safe_send(bot, a["user_id"], f"💛 Спасибо, что были у нас!\n\n💆 {esc(a['service_name'])}\n\n"
                                                   "Как вам визит? Оцените, пожалуйста:",
                                kb([btn(f"{i}⭐", f"rate:{a['id']}:{i}") for i in range(1, 6)], [btn("📅 Записаться снова", "m:book")]))


async def digest_tick(bot: Bot):
    n = now()
    today = n.date().isoformat()
    if n.hour < 9 or meta_get("digest_day") == today:
        return
    meta_set("digest_day", today)
    rows = q(APPT_JOIN + "WHERE a.status='confirmed' AND a.dt LIKE ? ORDER BY a.dt", (today + "%",))
    if rows:
        lines = [f"☀️ <b>Сегодня записей: {len(rows)}</b>\n"]
        lines += [f"{a['dt'][11:16]} — {esc(a['first_name'])} · {esc(a['service_name'])}" for a in rows]
        await notify_admins(bot, "\n".join(lines), kb([btn("📅 Расписание", f"adm:day:{n:%Y%m%d}")]))


async def background(bot: Bot):
    await asyncio.sleep(5)
    while True:
        try:
            await reminders_tick(bot)
            await digest_tick(bot)
        except Exception:
            log.exception("background tick")
        await asyncio.sleep(60)


# ============================ ЗАПУСК ============================
fb = Router()


@fb.message(StateFilter(None))
async def fallback(m: Message):
    await m.answer("Выберите действие в меню 👇", reply_markup=main_menu_kb(m.from_user.id))


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(Gate())
    dp.callback_query.outer_middleware(Gate())
    dp.include_routers(ar, r, fb)
    return dp


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if ":" not in BOT_TOKEN:
        raise SystemExit("BOT_TOKEN не задан (см. /etc/kylt/kylt.env)")
    if not ADMINS:
        log.warning("ADMIN_ID не задан — админ-панель недоступна")
    migrate_legacy()
    load_services()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    dp = build_dispatcher()
    try:
        await bot.set_my_commands([BotCommand(command="menu", description="Главное меню")])
        for aid in ADMINS:
            await bot.set_my_commands([BotCommand(command="menu", description="Главное меню"),
                                       BotCommand(command="admin", description="Админ-панель")],
                                      scope=BotCommandScopeChat(chat_id=aid))
    except Exception as e:
        log.warning("set_my_commands: %s", e)
    asyncio.create_task(background(bot))
    await bot.delete_webhook()
    log.info("✅ Бот запущен")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
