"""
КУЛЬТ — Telegram-бот записи, работающий поверх онлайн-записи YCLIENTS (Altegio).

Архитектура:
  YClients — клиент официального API онлайн-записи (услуги, время, запись, отмена).
             Авторизация — «ключ онлайн-записи» формы (ag_bk_pub_…), он создаётся в YCLIENTS:
             Онлайн-запись → настройки формы → вкладка «API-ключ» → «Создать API-ключ».
             Вход в личный кабинет по телефону НЕ нужен (и ключом не поддерживается):
             все записи оформляются на номер салона YC_PHONE, как будто его владелец записывается сам.
  SQLite   — связка «Telegram-пользователь ↔ запись (record_id + record_hash)», чтобы в меню клиента
             показывались ЕГО записи, а не все записи общего номера + напоминания.
  aiogram  — интерфейс: направление → услуга → дни/время → подтверждение → «Мои записи».

Если в форме включено подтверждение телефона по SMS, код приходит на YC_PHONE: бот просит админа
прислать его в чат (числом) и после этого завершает запись клиента.
"""
import asyncio
import html
import json
import logging
import os
import re
import sqlite3
import time
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import aiohttp
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand, BotCommandScopeChat, CallbackQuery, InlineKeyboardButton,
    InlineKeyboardMarkup, KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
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
MAP_URL = os.environ.get("KYLT_MAP_URL", "https://yandex.ru/maps/?pt=37.5151187,55.5254452&z=17&l=map")

# --- YCLIENTS ---
YC_BASE = os.environ.get("YC_BASE", "https://api.yclients.com/api/v1")   # для alteg.io: https://api.alteg.io/api/v1
YC_COMPANY_ID = os.environ.get("YC_COMPANY_ID", "1720345")               # ID филиала (Location) из ссылки /company/1720345
YC_FORM_ID = int(os.environ.get("YC_FORM_ID", "1952844"))                # ID формы: «1952844» в n1952844.yclients.ru
YC_BOOKING_KEY = os.environ.get("YC_BOOKING_KEY", "").strip()           # ключ онлайн-записи ag_bk_pub_…
_digits = re.sub(r"\D", "", os.environ.get("YC_PHONE", "+79919897678"))
YC_PHONE = "+" + _digits                                                  # номер, на который оформляются записи

HORIZON_DAYS = int(os.environ.get("KYLT_HORIZON_DAYS", "30"))   # на сколько дней вперёд искать время
MAX_DAYS = int(os.environ.get("KYLT_MAX_DAYS", "14"))           # сколько ближайших дней показывать
MIN_LEAD_MIN = int(os.environ.get("KYLT_MIN_LEAD_MIN", "60"))   # минимум за сколько минут до сеанса
MAX_ACTIVE = int(os.environ.get("KYLT_MAX_ACTIVE", "5"))        # максимум активных записей у клиента
CATALOG_TTL = 300                                                # кэш каталога услуг, сек

DB_FILE = os.path.join(DATA_DIR, "kylt.db")

WD = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
REMIND = [("1d", timedelta(days=1)), ("2h", timedelta(hours=2))]
QUIET_FROM, QUIET_TO = 21, 9


# ============================ УТИЛИТЫ ============================
def now() -> datetime:
    return datetime.now(TZ).replace(tzinfo=None)


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def money(n) -> str:
    return f"{int(n):,}".replace(",", " ") + " ₽"


def fmt_dt(dt) -> str:
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt[:16])
    return f"{WD[dt.weekday()]}, {dt:%d.%m.%Y} в {dt:%H:%M}"


def fmt_day(d: date) -> str:
    return f"{WD[d.weekday()]} {d:%d.%m}"


def price_label(s: dict) -> str:
    lo, hi = int(s.get("price_min") or 0), int(s.get("price_max") or 0)
    if not lo and not hi:
        return "по запросу"
    return money(lo) if lo == hi or not hi else f"{money(lo)[:-2]}–{money(hi)}"


def btn(text: str, cb: Optional[str] = None, url: Optional[str] = None) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, url=url) if url else InlineKeyboardButton(text=text, callback_data=cb)


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


HOME_BTN = btn("🏠 Меню", "m:home")


# ============================ YCLIENTS ============================
class YCError(Exception):
    """Ошибка API YCLIENTS. status — HTTP-код (0 — сеть)."""

    def __init__(self, msg: str, status: int = 0, error_code: str = ""):
        super().__init__(msg)
        self.status = status
        self.error_code = error_code


class YClients:
    def __init__(self):
        self.http: Optional[aiohttp.ClientSession] = None
        self._catalog = {"ts": 0.0, "services": [], "cats": {}}

    @property
    def ready(self) -> bool:
        return bool(YC_BOOKING_KEY)

    async def start(self):
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))

    async def close(self):
        if self.http:
            await self.http.close()

    async def call(self, method: str, path: str, *, params=None, body=None):
        if not YC_BOOKING_KEY:
            raise YCError("не задан YC_BOOKING_KEY", 401)
        headers = {"Authorization": f"Bearer {YC_BOOKING_KEY}", "Accept": "application/vnd.api.v2+json",
                   "Content-Type": "application/json"}
        try:
            async with self.http.request(method, YC_BASE + path, params=params, json=body, headers=headers) as resp:
                text, status = await resp.text(), resp.status
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise YCError(f"сеть: {e}") from e
        try:
            js = json.loads(text) if text else {}
        except ValueError:
            js = {}
        if status >= 400 or (isinstance(js, dict) and js.get("success") is False):
            meta = js.get("meta") if isinstance(js, dict) else None
            msg = (meta or {}).get("message") if isinstance(meta, dict) else None
            code = (meta or {}).get("error_code", "") if isinstance(meta, dict) else ""
            raise YCError(msg or f"HTTP {status}: {text[:200]}", status, str(code or ""))
        return js.get("data") if isinstance(js, dict) else js

    # ---------- каталог ----------
    async def catalog(self, force: bool = False) -> dict:
        c = self._catalog
        if not force and c["services"] and time.time() - c["ts"] < CATALOG_TTL:
            return c
        data = await self.call("GET", f"/book_services/{YC_COMPANY_ID}")
        services = data.get("services", []) if isinstance(data, dict) else (data or [])
        cats_raw = data.get("category", data.get("categories", [])) if isinstance(data, dict) else []
        services = [s for s in services if s.get("active", 1) and s.get("bookable", True)]
        cats = {int(x["id"]): x.get("title") or x.get("name") or "Услуги" for x in cats_raw}
        for s in services:
            cats.setdefault(int(s.get("category_id") or 0), "Другое")
        used = {int(s.get("category_id") or 0) for s in services}
        c.update(ts=time.time(), services=services, cats={k: v for k, v in cats.items() if k in used})
        return c

    async def staff(self, service_id: int) -> list:
        data = await self.call("GET", f"/book_staff/{YC_COMPANY_ID}", params=[("service_ids[]", service_id)])
        return [s for s in (data or []) if s.get("bookable", True)]

    async def _dates(self, service_id: int, staff_id: int, month_start: Optional[date] = None) -> list:
        params = [("service_ids[]", service_id), ("staff_id", staff_id)]
        if month_start:
            params.append(("date", month_start.isoformat()))
        data = await self.call("GET", f"/book_dates/{YC_COMPANY_ID}", params=params)
        return (data or {}).get("booking_dates", []) if isinstance(data, dict) else []

    async def _times(self, service_id: int, staff_id: int, day: str) -> list:
        data = await self.call("GET", f"/book_times/{YC_COMPANY_ID}/{staff_id}/{day}",
                               params=[("service_ids[]", service_id)])
        return data or []

    async def _collect(self, service_id: int, staff: list) -> dict:
        today = now().date()
        horizon = today + timedelta(days=HORIZON_DAYS)
        next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        sem = asyncio.Semaphore(4)

        async def guarded(coro):
            async with sem:
                return await coro

        months = [None] + ([next_month] if horizon >= next_month else [])
        jobs = [(st["id"], m) for st in staff for m in months]
        res = await asyncio.gather(*[guarded(self._dates(service_id, sid, m)) for sid, m in jobs],
                                   return_exceptions=True)
        days_by_staff: dict = {}
        errors = []
        for (sid, _), r in zip(jobs, res):
            if isinstance(r, Exception):
                errors.append(r)
                continue
            for d in r:
                if today <= date.fromisoformat(d) <= horizon:
                    days_by_staff.setdefault(sid, set()).add(d)
        if not days_by_staff and errors and len(errors) == len(jobs):
            raise errors[0]
        first_days = sorted({d for ds in days_by_staff.values() for d in ds})[:MAX_DAYS]
        names = {st["id"]: st.get("name", "Мастер") for st in staff}
        jobs2 = [(sid, d) for sid, ds in days_by_staff.items() for d in sorted(ds) if d in first_days]
        res2 = await asyncio.gather(*[guarded(self._times(service_id, sid, d)) for sid, d in jobs2],
                                    return_exceptions=True)
        limit = now() + timedelta(minutes=MIN_LEAD_MIN)
        out: dict = {}
        for (sid, d), r in zip(jobs2, res2):
            if isinstance(r, Exception):
                log.warning("book_times staff=%s %s: %s", sid, d, r)
                continue
            for t in r:
                hhmm = t.get("time") or (t.get("datetime") or "")[11:16]
                if not hhmm or datetime.fromisoformat(f"{d}T{hhmm}") < limit:
                    continue
                out.setdefault(d, {}).setdefault(hhmm, {
                    "staff_id": sid, "staff": names.get(sid, ""), "dt": f"{d}T{hhmm}:00"})
        return dict(sorted(out.items()))

    async def collect_slots(self, service_id: int) -> dict:
        """Всё свободное время по услуге: {'2026-12-22': {'10:00': {'staff_id':0,'staff':'','dt':'2026-12-22T10:00:00'}}}.
        Сначала «любой мастер» (staff_id=0, YCLIENTS сам выберет), если пусто — перебор мастеров услуги."""
        out = {}
        try:
            out = await self._collect(service_id, [{"id": 0, "name": ""}])
        except YCError as e:
            if e.status in (401, 403):
                raise
            log.warning("staff_id=0: %s — пробую по мастерам", e)
        if out:
            return out
        staff = await self.staff(service_id)
        return await self._collect(service_id, staff) if staff else {}

    # ---------- запись ----------
    async def send_code(self):
        await self.call("POST", f"/book_code/{YC_COMPANY_ID}", body={"phone": YC_PHONE})

    async def book(self, service_id: int, staff_id: int, dt: str, fullname: str, comment: str,
                   code: Optional[str] = None) -> dict:
        body = {
            "phone": YC_PHONE, "fullname": fullname, "email": "", "comment": comment,
            "bookform_id": YC_FORM_ID,
            "appointments": [{"id": 1, "services": [service_id], "staff_id": staff_id, "datetime": dt[:19]}],
        }
        if code:
            body["code"] = code
        data = await self.call("POST", f"/book_record/{YC_COMPANY_ID}", body=body)
        item = data[0] if isinstance(data, list) and data else (data or {})
        if not item.get("record_id"):
            raise YCError("YCLIENTS не вернул номер записи")
        return item

    async def cancel(self, record_id: int, record_hash: str):
        await self.call("DELETE", f"/user/records/{record_id}/{record_hash}")


yc = YClients()
# клиенты, чья запись ждёт SMS-код (он приходит на YC_PHONE): список словарей
pending: list = []


# ============================ БАЗА ДАННЫХ ============================
os.makedirs(DATA_DIR, exist_ok=True)
db = sqlite3.connect(DB_FILE, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(
    tg_id INTEGER PRIMARY KEY, username TEXT DEFAULT '', first_name TEXT DEFAULT '',
    phone TEXT DEFAULT '', registered_at TEXT, unreachable INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS bookings(
    id INTEGER PRIMARY KEY AUTOINCREMENT, tg_id INTEGER, record_id INTEGER, record_hash TEXT,
    service_id INTEGER, service_name TEXT, staff_name TEXT, price INTEGER DEFAULT 0,
    dt TEXT, status TEXT DEFAULT 'active', created_at TEXT, reminders TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS ix_b_user ON bookings(tg_id, status, dt);
""")
db.commit()


def q(sql, args=()):
    return db.execute(sql, args).fetchall()


def q1(sql, args=()):
    return db.execute(sql, args).fetchone()


def ex(sql, args=()):
    cur = db.execute(sql, args)
    db.commit()
    return cur


def upsert_user(u, phone: str = ""):
    ex("INSERT INTO users(tg_id,username,first_name,phone,registered_at) VALUES(?,?,?,?,?) "
       "ON CONFLICT(tg_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name, unreachable=0, "
       "phone=CASE WHEN excluded.phone!='' THEN excluded.phone ELSE users.phone END",
       (u.id, u.username or "", u.first_name or "", phone, now().isoformat(timespec="seconds")))


def active_bookings(uid: int) -> list:
    return q("SELECT * FROM bookings WHERE tg_id=? AND status='active' AND dt>=? ORDER BY dt",
             (uid, (now() - timedelta(hours=1)).isoformat(timespec="minutes")))


# ============================ UI ============================
async def show(ev, text: str, markup: Optional[InlineKeyboardMarkup] = None):
    if isinstance(ev, CallbackQuery):
        try:
            await ev.message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
            await ev.message.answer(text, reply_markup=markup)
    else:
        await ev.answer(text, reply_markup=markup)


async def notify_admins(bot: Bot, text: str, markup=None):
    for aid in ADMINS:
        try:
            await bot.send_message(aid, text, reply_markup=markup)
        except Exception as e:
            log.warning("notify admin %s: %s", aid, e)


async def safe_send(bot: Bot, uid: int, text: str, markup=None) -> bool:
    try:
        await bot.send_message(uid, text, reply_markup=markup)
        return True
    except TelegramForbiddenError:
        ex("UPDATE users SET unreachable=1 WHERE tg_id=?", (uid,))
    except Exception as e:
        log.warning("send to %s: %s", uid, e)
    return False


def main_menu_kb() -> InlineKeyboardMarkup:
    return kb([btn("📅 Записаться", "m:book"), btn("📋 Мои записи", "m:my")],
              [btn("📍 Контакты", "m:contacts")])


def home_text(uid: int) -> str:
    t = f"🌸 <b>{esc(SALON)}</b>\n\nВыберите действие:"
    mine = active_bookings(uid)
    if mine:
        b = mine[0]
        t += f"\n\n📌 <b>Активная запись</b>\n💆 {esc(b['service_name'])}\n📅 {fmt_dt(b['dt'])}"
        if len(mine) > 1:
            t += f"\n…и ещё {len(mine) - 1}"
    return t


def booking_card(b) -> str:
    t = ["📋 <b>Запись</b>", f"💆 {esc(b['service_name'])}", f"📅 {fmt_dt(b['dt'])}"]
    if b["staff_name"]:
        t.append(f"👩‍🎨 Мастер: {esc(b['staff_name'])}")
    if b["price"]:
        t.append(f"💰 от {money(b['price'])}")
    t.append(f"📍 {esc(ADDRESS)}")
    return "\n".join(t)


class Reg(StatesGroup):
    phone = State()


class Gate(BaseMiddleware):
    async def __call__(self, handler, event, data):
        u = event.from_user
        if u is None:
            return
        if isinstance(event, CallbackQuery):
            try:
                await event.answer()
            except Exception:
                pass
        if not q1("SELECT 1 FROM users WHERE tg_id=?", (u.id,)):
            if isinstance(event, Message) and event.text and event.text.startswith("/start"):
                pass
            elif isinstance(event, Message):
                st: FSMContext = data.get("state")
                if not (st and await st.get_state() == Reg.phone.state):
                    upsert_user(u)
            else:
                upsert_user(u)
        else:
            upsert_user(u)
        return await handler(event, data)


r = Router()
ar = Router()


# ============================ СТАРТ ============================
def contact_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Поделиться номером", request_contact=True)],
                                         [KeyboardButton(text="Пропустить")]],
                               resize_keyboard=True, one_time_keyboard=True)


@r.message(CommandStart())
async def cmd_start(m: Message, state: FSMContext):
    await state.clear()
    row = q1("SELECT phone FROM users WHERE tg_id=?", (m.from_user.id,))
    if row is None:
        upsert_user(m.from_user)
        await m.answer(f"👋 Добро пожаловать в <b>{esc(SALON)}</b>!\n\n"
                       "Оставьте номер телефона, чтобы мастер мог связаться с вами, или нажмите «Пропустить».",
                       reply_markup=contact_kb())
        await state.set_state(Reg.phone)
        return
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb())


@r.message(Reg.phone, F.contact)
async def reg_contact(m: Message, state: FSMContext):
    phone = m.contact.phone_number
    phone = phone if phone.startswith("+") else "+" + phone
    upsert_user(m.from_user, phone)
    await state.clear()
    await m.answer("✅ Готово!", reply_markup=ReplyKeyboardRemove())
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb())


@r.message(Reg.phone)
async def reg_skip(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Хорошо 🙂", reply_markup=ReplyKeyboardRemove())
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb())


@r.message(Command("menu"))
async def cmd_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(home_text(m.from_user.id), reply_markup=main_menu_kb())


@r.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    return


@r.callback_query(F.data == "m:home")
async def menu_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, home_text(cb.from_user.id), main_menu_kb())


@r.callback_query(F.data == "m:contacts")
async def contacts(cb: CallbackQuery):
    await show(cb, f"📍 <b>{esc(SALON)}</b>\n\nАдрес: {esc(ADDRESS)}\nТелефон: {esc(PHONE)}",
               kb([btn("🗺 Карта", url=MAP_URL)], [btn("💬 Написать менеджеру", url=f"https://t.me/{MANAGER_TG}")],
                  [HOME_BTN]))


# ============================ ЗАПИСЬ ============================
PAGE = 8
UNAVAILABLE = ("⏳ Запись временно недоступна. Попробуйте позже или позвоните: " + PHONE)


async def guard_ready(cb: CallbackQuery, bot: Bot) -> bool:
    if yc.ready:
        return True
    await notify_admins(bot, "⚠️ Запись не работает: не задан <code>YC_BOOKING_KEY</code> "
                             "(ключ онлайн-записи из YCLIENTS: Онлайн-запись → форма → «API-ключ»).")
    await show(cb, UNAVAILABLE, kb([HOME_BTN]))
    return False


@r.callback_query(F.data == "m:book")
async def book_cats(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await state.clear()
    if not await guard_ready(cb, bot):
        return
    try:
        cat = await yc.catalog(force=True)
    except YCError as e:
        log.error("catalog: %s", e)
        await show(cb, "😔 Не получилось загрузить услуги. Попробуйте позже.", kb([HOME_BTN]))
        return
    rows = [[btn(title, f"c:{cid}:0")] for cid, title in cat["cats"].items()]
    rows.append([HOME_BTN])
    await show(cb, "💆 <b>Запись</b>\nВыберите направление — курс лечения или массаж:", kb(*rows))


@r.callback_query(F.data.startswith("c:"))
async def book_services(cb: CallbackQuery, bot: Bot):
    _, cid, page = cb.data.split(":")
    cid, page = int(cid), int(page)
    cat = await yc.catalog()
    items = [s for s in cat["services"] if int(s.get("category_id") or 0) == cid]
    if not items:
        await show(cb, "В этом разделе пока нет услуг.", kb([btn("⬅️ Назад", "m:book")]))
        return
    pages = (len(items) + PAGE - 1) // PAGE
    page = min(max(page, 0), pages - 1)
    rows = [[btn(f"{s['title'].strip()} — {price_label(s)}", f"s:{s['id']}")]
            for s in items[page * PAGE:(page + 1) * PAGE]]
    if pages > 1:
        rows.append([btn("◀️" if page else " ", f"c:{cid}:{page - 1}" if page else "noop"),
                     btn(f"{page + 1}/{pages}", "noop"),
                     btn("▶️" if page < pages - 1 else " ", f"c:{cid}:{page + 1}" if page < pages - 1 else "noop")])
    rows.append([btn("⬅️ Назад", "m:book")])
    await show(cb, f"<b>{esc(cat['cats'].get(cid, ''))}</b>\nВыберите услугу:", kb(*rows))


@r.callback_query(F.data.startswith("s:"))
async def book_pick_service(cb: CallbackQuery, state: FSMContext, bot: Bot):
    if not await guard_ready(cb, bot):
        return
    sid = int(cb.data.split(":")[1])
    cat = await yc.catalog()
    svc = next((s for s in cat["services"] if int(s["id"]) == sid), None)
    if not svc:
        await show(cb, "Услуга не найдена.", kb([btn("⬅️ Назад", "m:book")]))
        return
    if len(active_bookings(cb.from_user.id)) >= MAX_ACTIVE:
        await show(cb, f"У вас уже {MAX_ACTIVE} активных записей. Отмените лишнюю в разделе «Мои записи».",
                   kb([btn("📋 Мои записи", "m:my")], [HOME_BTN]))
        return
    await show(cb, f"🔎 Ищу свободное время на «{esc(svc['title'].strip())}»…")
    try:
        slots = await yc.collect_slots(sid)
    except YCError as e:
        log.error("collect_slots: %s (HTTP %s)", e, e.status)
        if e.status in (401, 404):
            await notify_admins(bot, f"⚠️ YCLIENTS отклонил запрос расписания (HTTP {e.status}): {esc(e)}\n"
                                     "Проверьте YC_BOOKING_KEY, YC_COMPANY_ID, YC_FORM_ID и YC_BASE.")
        await show(cb, "😔 Не получилось получить расписание. Попробуйте позже.",
                   kb([btn("⬅️ Назад", "m:book")]))
        return
    if not slots:
        await show(cb, f"На ближайшие {HORIZON_DAYS} дней свободного времени нет 😔\n"
                       f"Позвоните нам: {esc(PHONE)}", kb([btn("⬅️ Назад", "m:book")], [HOME_BTN]))
        return
    await state.update_data(svc_id=sid, svc_title=svc["title"].strip(),
                            svc_price=int(svc.get("price_min") or 0), slots=slots)
    await step_days(cb, state)


async def step_days(cb: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    slots = d["slots"]
    rows, row = [], []
    for day, times in slots.items():
        row.append(btn(f"{fmt_day(date.fromisoformat(day))} · {len(times)}", f"d:{day}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([btn("⬅️ Другая услуга", "m:book"), HOME_BTN])
    total = sum(len(t) for t in slots.values())
    await show(cb, f"💆 <b>{esc(d['svc_title'])}</b>\n\nСвободно окон: <b>{total}</b>. Выберите день "
                   "(число — сколько окон в этот день):", kb(*rows))


@r.callback_query(F.data.startswith("d:"))
async def book_pick_day(cb: CallbackQuery, state: FSMContext):
    day = cb.data[2:]
    d = await state.get_data()
    times = (d.get("slots") or {}).get(day)
    if not times:
        await show(cb, "Сессия устарела. Начните запись заново.", kb([btn("📅 Записаться", "m:book")]))
        return
    rows, row = [], []
    for hhmm in sorted(times):
        row.append(btn(hhmm, f"t:{day}:{hhmm.replace(':', '')}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([btn("⬅️ Другой день", "back:days")])
    await show(cb, f"💆 <b>{esc(d['svc_title'])}</b>\n📅 {fmt_day(date.fromisoformat(day))}\n\nВыберите время:",
               kb(*rows))


@r.callback_query(F.data == "back:days")
async def back_days(cb: CallbackQuery, state: FSMContext):
    if "slots" not in await state.get_data():
        await show(cb, "Сессия устарела.", kb([btn("📅 Записаться", "m:book")]))
        return
    await step_days(cb, state)


@r.callback_query(F.data.startswith("t:"))
async def book_pick_time(cb: CallbackQuery, state: FSMContext):
    _, day, hm = cb.data.split(":")
    hhmm = f"{hm[:2]}:{hm[2:]}"
    d = await state.get_data()
    slot = ((d.get("slots") or {}).get(day) or {}).get(hhmm)
    if not slot:
        await show(cb, "Это время уже недоступно. Выберите другое.", kb([btn("⬅️ Назад", "back:days")]))
        return
    await state.update_data(pick={"day": day, "time": hhmm, **slot})
    await show(cb, f"Проверьте запись:\n\n💆 {esc(d['svc_title'])}\n📅 {fmt_dt(f'{day}T{hhmm}')}\n"
                   f"{'👩‍🎨 Мастер: ' + esc(slot['staff']) + chr(10) if slot['staff'] else ''}📍 {esc(ADDRESS)}",
               kb([btn("✅ Записаться", "book:ok")], [btn("⬅️ Другое время", f"d:{day}")], [HOME_BTN]))


def client_contact(u, phone: str) -> str:
    return " · ".join(x for x in [f"Telegram: {u.full_name}", f"@{u.username}" if u.username else "",
                                  phone, f"tg_id {u.id}"] if x)


async def finish_booking(bot: Bot, uid: int, d: dict, rec: dict, edit_cb: Optional[CallbackQuery] = None):
    p = d["pick"]
    dt_local = f"{p['day']}T{p['time']}"
    ex("INSERT INTO bookings(tg_id,record_id,record_hash,service_id,service_name,staff_name,price,dt,created_at) "
       "VALUES(?,?,?,?,?,?,?,?,?)",
       (uid, rec["record_id"], str(rec.get("record_hash") or ""), d["svc_id"], d["svc_title"], p.get("staff", ""),
        d.get("svc_price", 0), dt_local, now().isoformat(timespec="seconds")))
    text = (f"🎉 <b>Вы записаны!</b>\n\n💆 {esc(d['svc_title'])}\n📅 {fmt_dt(dt_local)}\n"
            f"{'👩‍🎨 ' + esc(p['staff']) + chr(10) if p.get('staff') else ''}📍 {esc(ADDRESS)}")
    markup = kb([btn("📋 Мои записи", "m:my")], [HOME_BTN])
    if edit_cb:
        await show(edit_cb, text, markup)
    else:
        await safe_send(bot, uid, text, markup)
    u = q1("SELECT * FROM users WHERE tg_id=?", (uid,))
    await notify_admins(bot, f"🆕 Новая запись из бота\n{esc(u['first_name'] if u else uid)}"
                             f"{' @' + esc(u['username']) if u and u['username'] else ''}\n"
                             f"💆 {esc(d['svc_title'])}\n📅 {fmt_dt(dt_local)}")


@r.callback_query(F.data == "book:ok")
async def book_confirm(cb: CallbackQuery, state: FSMContext, bot: Bot):
    d = await state.get_data()
    p = d.get("pick")
    if not p or "svc_id" not in d:
        await show(cb, "Сессия устарела. Начните запись заново.", kb([btn("📅 Записаться", "m:book")]))
        return
    if not await guard_ready(cb, bot):
        return
    u = cb.from_user
    row = q1("SELECT phone FROM users WHERE tg_id=?", (u.id,))
    fullname = u.full_name or "Клиент Telegram"
    comment = "Запись из Telegram-бота. " + client_contact(u, row["phone"] if row and row["phone"] else "")
    await show(cb, "⏳ Записываю…")
    try:
        rec = await yc.book(int(d["svc_id"]), int(p["staff_id"]), p["dt"], fullname, comment)
    except YCError as e:
        log.error("book: %s (HTTP %s)", e, e.status)
        if e.status == 403:      # форма просит подтвердить телефон кодом из SMS — он придёт на номер салона
            try:
                await yc.send_code()
            except YCError as e2:
                log.error("send_code: %s", e2)
                await show(cb, "😔 Не удалось отправить код подтверждения. Попробуйте позже.", kb([HOME_BTN]))
                return
            for old in pending:      # новый код отменяет предыдущий
                await safe_send(bot, old["uid"], "Запись не подтверждена — выпущен новый код. Запишитесь ещё раз 🙏")
            pending[:] = [{"uid": u.id, "d": d, "fullname": fullname, "comment": comment}]
            await state.clear()
            await show(cb, "⏳ Подтверждаем запись — это займёт пару минут. Мы пришлём сообщение, когда всё будет готово.",
                       kb([HOME_BTN]))
            await notify_admins(bot, f"🔐 Для записи нужен SMS-код (пришёл на {esc(YC_PHONE)}).\n"
                                     f"Клиент: {esc(u.full_name)}, «{esc(d['svc_title'])}», {fmt_dt(p['day'] + 'T' + p['time'])}.\n"
                                     "Пришлите код сюда числом.")
            return
        if e.status in (401, 404):
            await notify_admins(bot, f"⚠️ YCLIENTS отклонил запись (HTTP {e.status}): {esc(e)}\n"
                                     "Проверьте YC_BOOKING_KEY, YC_COMPANY_ID, YC_FORM_ID.")
        msg = "😔 Не удалось записать — возможно, это время только что заняли. Выберите другое."
        if e.error_code == "online_booking_refused" or e.status == 434:
            msg = f"😔 Эту запись нельзя оформить онлайн. Позвоните нам: {esc(PHONE)}"
        if e.status == 409 or e.status >= 500 or e.status == 0:
            msg = ("😔 Не удалось подтвердить запись. Возможно, она всё же оформилась — "
                   f"проверьте у администратора: {esc(PHONE)}")
        await show(cb, msg, kb([btn("🔄 Выбрать заново", f"s:{d['svc_id']}")], [HOME_BTN]))
        return
    await state.clear()
    await finish_booking(bot, u.id, d, rec, edit_cb=cb)


# ============================ МОИ ЗАПИСИ ============================
@r.callback_query(F.data == "m:my")
async def my_list(cb: CallbackQuery):
    mine = active_bookings(cb.from_user.id)
    if not mine:
        await show(cb, "У вас нет активных записей.", kb([btn("📅 Записаться", "m:book")], [HOME_BTN]))
        return
    rows = [[btn(f"{b['dt'][8:10]}.{b['dt'][5:7]} {b['dt'][11:16]} · {b['service_name'][:30]}", f"my:{b['id']}")]
            for b in mine]
    rows.append([btn("📅 Записаться ещё", "m:book")])
    rows.append([HOME_BTN])
    await show(cb, "📋 <b>Ваши активные записи</b>", kb(*rows))


def own_booking(bid: int, uid: int):
    return q1("SELECT * FROM bookings WHERE id=? AND tg_id=?", (bid, uid))


@r.callback_query(F.data.startswith("my:"))
async def my_view(cb: CallbackQuery):
    b = own_booking(int(cb.data.split(":")[1]), cb.from_user.id)
    if not b or b["status"] != "active":
        await show(cb, "Запись не найдена.", kb([btn("📋 Мои записи", "m:my")]))
        return
    await show(cb, booking_card(b), kb([btn("❌ Отменить запись", f"cx:{b['id']}")], [btn("⬅️ Назад", "m:my")]))


@r.callback_query(F.data.startswith("cx:"))
async def my_cancel_ask(cb: CallbackQuery):
    b = own_booking(int(cb.data.split(":")[1]), cb.from_user.id)
    if not b or b["status"] != "active":
        await show(cb, "Запись не найдена.", kb([btn("📋 Мои записи", "m:my")]))
        return
    await show(cb, f"Отменить запись?\n\n💆 {esc(b['service_name'])}\n📅 {fmt_dt(b['dt'])}",
               kb([btn("Да, отменить", f"cy:{b['id']}")], [btn("Нет", f"my:{b['id']}")]))


@r.callback_query(F.data.startswith("cy:"))
async def my_cancel_do(cb: CallbackQuery, bot: Bot):
    b = own_booking(int(cb.data.split(":")[1]), cb.from_user.id)
    if not b or b["status"] != "active":
        await show(cb, "Запись не найдена.", kb([btn("📋 Мои записи", "m:my")]))
        return
    try:
        await yc.cancel(b["record_id"], b["record_hash"])
    except YCError as e:
        log.error("cancel: %s", e)
        await notify_admins(bot, f"⚠️ Клиент {esc(cb.from_user.full_name)} (tg {cb.from_user.id}) просит отменить запись "
                                 f"#{b['record_id']} ({esc(b['service_name'])}, {fmt_dt(b['dt'])}), "
                                 f"но автоматическая отмена не удалась: {esc(e)}")
        await show(cb, "Не получилось отменить автоматически — мы передали запрос администратору, "
                       f"он отменит запись вручную. Или позвоните: {esc(PHONE)}", kb([HOME_BTN]))
        return
    ex("UPDATE bookings SET status='cancelled' WHERE id=?", (b["id"],))
    await show(cb, "✅ Запись отменена.", kb([btn("📅 Записаться снова", "m:book")], [HOME_BTN]))
    await notify_admins(bot, f"❌ Клиент отменил запись\n{esc(cb.from_user.full_name)}\n"
                             f"💆 {esc(b['service_name'])}\n📅 {fmt_dt(b['dt'])}")


# ============================ АДМИН ============================
def is_admin(m: Message) -> bool:
    return m.from_user.id in ADMINS


async def apply_code(m: Message, code: str, bot: Bot):
    if not pending:
        await m.answer("Сейчас нет записей, ожидающих код.")
        return
    item = pending[0]
    try:
        rec = await yc.book(int(item["d"]["svc_id"]), int(item["d"]["pick"]["staff_id"]), item["d"]["pick"]["dt"],
                            item["fullname"], item["comment"], code=code)
    except YCError as e:
        if e.status in (403, 429):
            await m.answer(f"❌ Код не принят: {esc(e)}\nПришлите верный код ещё раз.")
            return
        pending.clear()
        await safe_send(bot, item["uid"], "😔 Не удалось завершить запись. Выберите время заново.",
                        kb([btn("📅 Записаться", "m:book")]))
        await m.answer(f"❌ Запись не создана: {esc(e)}")
        return
    pending.clear()
    await finish_booking(bot, item["uid"], item["d"], rec)
    await m.answer("✅ Код принят, клиент записан.")


@ar.message(Command("code"), F.func(is_admin))
async def adm_code(m: Message, bot: Bot):
    code = re.sub(r"\D", "", m.text or "")
    if not code:
        await m.answer("Использование: <code>/code 1234</code>")
        return
    await apply_code(m, code, bot)


@ar.message(Command("status"), F.func(is_admin))
async def adm_status(m: Message):
    n = q1("SELECT COUNT(*) c FROM bookings WHERE status='active'")["c"]
    key = (YC_BOOKING_KEY[:12] + "…") if YC_BOOKING_KEY else "❌ не задан"
    try:
        cat = await yc.catalog(force=True)
        api = f"✅ ответ получен, услуг: {len(cat['services'])}"
    except YCError as e:
        api = f"❌ {esc(e)} (HTTP {e.status})"
    await m.answer(f"<b>YCLIENTS</b>\nКлюч: {esc(key)}\nAPI: {api}\nБаза: {esc(YC_BASE)}\n"
                   f"Филиал: {esc(YC_COMPANY_ID)} · форма: {YC_FORM_ID}\nЗаписи оформляются на: {esc(YC_PHONE)}\n"
                   f"Ждут SMS-код: {len(pending)}\nАктивных записей в боте: {n}")


@ar.message(F.func(is_admin), F.text.regexp(r"^\s*\d{4,6}\s*$"), StateFilter(None))
async def adm_plain_code(m: Message, bot: Bot):
    await apply_code(m, m.text.strip(), bot)


# ============================ НАПОМИНАНИЯ ============================
async def reminders_tick(bot: Bot):
    n = now()
    for b in q("SELECT b.*, u.unreachable FROM bookings b LEFT JOIN users u ON u.tg_id=b.tg_id "
               "WHERE b.status='active'"):
        dt = datetime.fromisoformat(b["dt"])
        sent = json.loads(b["reminders"] or "[]")
        if n >= dt + timedelta(hours=2):
            ex("UPDATE bookings SET status='done' WHERE id=?", (b["id"],))
            continue
        if dt <= n:
            continue
        due = [(k, off) for k, off in REMIND if n >= dt - off]
        if not due:
            continue
        key = min(due, key=lambda x: x[1])[0]
        if key in sent or (key != "2h" and not QUIET_TO <= n.hour < QUIET_FROM):
            continue
        sent = sorted(set(sent) | {k for k, _ in due})
        ex("UPDATE bookings SET reminders=? WHERE id=?", (json.dumps(sent), b["id"]))
        if not b["unreachable"]:
            head = "🌿 <b>Завтра</b> ждём вас" if key == "1d" else "✨ <b>Скоро встретимся!</b> Сеанс через пару часов"
            await safe_send(bot, b["tg_id"], f"{head}\n\n💆 {esc(b['service_name'])}\n📅 {fmt_dt(b['dt'])}\n"
                                              f"📍 {esc(ADDRESS)}", kb([btn("❌ Отменить", f"cx:{b['id']}")]))


async def background(bot: Bot):
    await asyncio.sleep(5)
    while True:
        try:
            await reminders_tick(bot)
        except Exception:
            log.exception("background tick")
        await asyncio.sleep(60)


# ============================ ЗАПУСК ============================
fb = Router()


@fb.message(StateFilter(None))
async def fallback(m: Message):
    await m.answer("Выберите действие в меню 👇", reply_markup=main_menu_kb())


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if ":" not in BOT_TOKEN:
        raise SystemExit("BOT_TOKEN не задан")
    if not YC_BOOKING_KEY:
        log.error("YC_BOOKING_KEY не задан — бот запустится, но запись работать не будет (см. описание в начале bot.py)")
    if not ADMINS:
        log.warning("ADMIN_ID не задан — некому будет присылать SMS-код подтверждения записи")
    await yc.start()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(Gate())
    dp.callback_query.outer_middleware(Gate())
    dp.include_routers(ar, r, fb)
    try:
        await bot.set_my_commands([BotCommand(command="menu", description="Главное меню")])
        for aid in ADMINS:
            await bot.set_my_commands([BotCommand(command="menu", description="Главное меню"),
                                       BotCommand(command="status", description="Проверка связи с YCLIENTS")],
                                      scope=BotCommandScopeChat(chat_id=aid))
    except Exception as e:
        log.warning("set_my_commands: %s", e)
    if not YC_BOOKING_KEY:
        await notify_admins(bot, "⚠️ Бот запущен, но не задан <code>YC_BOOKING_KEY</code> — запись не работает. "
                                 "Создайте ключ: YCLIENTS → Онлайн-запись → форма → «API-ключ» → «Создать API-ключ».")
    asyncio.create_task(background(bot))
    await bot.delete_webhook()
    log.info("✅ Бот запущен")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await yc.close()


if __name__ == "__main__":
    asyncio.run(main())
