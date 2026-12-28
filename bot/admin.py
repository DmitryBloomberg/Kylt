"""
Админ-панель бота: команда /admin.

Главный админ (ADMIN_ID из настроек) добавляет и удаляет админов и работает с файлом данных.
Остальные админы видят подписки, блокируют клиентов и делают рассылки.
"""
import asyncio
import html
import io
import logging
import time
from datetime import datetime, timezone

from aiogram import BaseMiddleware, Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message

import storage

log = logging.getLogger("KYLT.admin")

PAGE = 10                     # записей на странице списка
SYNC_EVERY = 3600             # как часто перечитывать подписки из панели, сек
SAVE_EVERY = 30               # как часто проверять, изменились ли данные, сек
SEND_COPY_EVERY = 86400       # как часто присылать файл данных главному админу, сек

core = None                   # модуль bot.py (база, панель, клавиатуры)
router = Router()
router.message.filter(F.chat.type == "private")
broadcast_task = None


class Form(StatesGroup):
    find_user = State()
    new_admin = State()
    broadcast = State()
    confirm = State()
    upload = State()


def setup(bot_module):
    global core
    core = bot_module
    storage.init_tables(core.db)
    storage.autoload(core.db, core.DATA_DIR)


# ============================ ПРАВА ============================
def is_owner(tg_id: int) -> bool:
    return str(tg_id) == core.ADMIN_ID


def is_admin(tg_id: int) -> bool:
    return is_owner(tg_id) or core.one("SELECT 1 FROM admins WHERE tg_id=?", tg_id) is not None


def is_blocked(tg_id: int) -> bool:
    return not is_admin(tg_id) and core.one("SELECT 1 FROM blocked WHERE tg_id=?", tg_id) is not None


class Gatekeeper(BaseMiddleware):
    """Запоминает клиентов, не пускает заблокированных и сбрасывает незаконченный ввод."""

    async def __call__(self, handler, event, data):
        user = event.from_user
        message = event if isinstance(event, Message) else event.message
        if not user or not message or message.chat.type != "private":
            return await handler(event, data)
        core.run("INSERT INTO users(tg_id,username,full_name,created_at) VALUES(?,?,?,?) "
                 "ON CONFLICT(tg_id) DO UPDATE SET username=excluded.username, "
                 "full_name=excluded.full_name, reachable=1",
                 user.id, user.username, user.full_name, time.time())
        if is_blocked(user.id):
            text = f"Доступ к боту ограничен. Поддержка: {core.SUPPORT}"
            if isinstance(event, CallbackQuery):
                await event.answer(text, show_alert=True)
            else:
                await event.answer(text)
            return None
        state: FSMContext = data.get("state")
        if state:
            leaving = (event.data or "").split(":")[0] != "adm" if isinstance(event, CallbackQuery) \
                else (event.text or "").startswith("/")
            if leaving:
                await state.clear()
                data["raw_state"] = None
        return await handler(event, data)


# ============================ ПОМОЩНИКИ ============================
def name_of(tg_id: int) -> str:
    u = core.one("SELECT username, full_name FROM users WHERE tg_id=?", tg_id)
    title = html.escape((u and u["full_name"]) or "Без имени")
    if u and u["username"]:
        title += f" @{u['username']}"
    return f"{title} (<code>{tg_id}</code>)"


def find_user(text: str):
    text = (text or "").strip().lstrip("@")
    if text.isascii() and text.isdigit():
        return int(text) if len(text) <= 15 else None
    row = core.one("SELECT tg_id FROM users WHERE username=? COLLATE NOCASE", text)
    return row["tg_id"] if row else None


async def all_panel_users() -> list:
    """Все клиенты этого бота из панели (имя tg_<id>)."""
    result, start = [], 0
    while True:
        data = await core.panel("GET", f"/users?start={start}&size=500")
        for u in data["users"]:
            tail = u["username"][3:]
            if u["username"].startswith("tg_") and tail.isdigit():
                result.append({**u, "telegramId": int(tail)})
        start += len(data["users"])
        if not data["users"] or start >= data["total"]:
            return result


def is_active(user: dict) -> bool:
    return user["status"] == "ACTIVE" and core.parse_iso(user["expireAt"]) > time.time()


async def active_subscriptions() -> list:
    users = await all_panel_users()
    storage.save_subscriptions(core.db, users)
    return sorted(filter(is_active, users), key=lambda u: core.parse_iso(u["expireAt"]))


def day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d.%m.%Y")


async def set_panel_access(tg_id: int, enabled: bool) -> str:
    """Включает или отключает VPN клиента. Возвращает пометку для админа."""
    try:
        user = await core.panel_user(tg_id)
        if not user:
            return "Подписки в панели нет."
        if enabled and core.parse_iso(user["expireAt"]) < time.time():
            return "Срок подписки уже истёк, включать нечего."
        if (user["status"] == "DISABLED") != enabled:
            return "VPN уже в нужном состоянии."
        key = user.get("uuid") or user.get("id")   # зависит от версии панели
        await core.panel("POST", f"/users/{key}/actions/{'enable' if enabled else 'disable'}")
        return "VPN включён." if enabled else "VPN отключён в панели."
    except core.APIError as e:
        log.warning("доступ %s: %s", tg_id, e)
        return "⚠️ Панель не ответила, VPN не переключён. Откройте клиента и повторите."


# ============================ МЕНЮ ============================
def menu_kb(uid: int):
    b = core.btn
    rows = [[b("📊 Активные подписки", "adm:subs:0")],
            [b("👤 Найти клиента", "adm:find"), b("🚫 Заблокированные", "adm:blocked:0")],
            [b("📢 Рассылка", "adm:cast")]]
    if is_owner(uid):
        rows.append([b("👮 Админы", "adm:admins"), b("💾 Данные", "adm:data")])
    return core.kb(*rows)


PAID_SQL = "SELECT COUNT(*) FROM orders WHERE status='done'"


def menu_text() -> str:
    count = lambda sql: core.one(sql)[0]
    return ("<b>Админ-панель</b>\n\n"
            f"👥 Клиентов: {count('SELECT COUNT(*) FROM users')}\n"
            f"🚫 Заблокировано: {count('SELECT COUNT(*) FROM blocked')}\n"
            f"💰 Оплачено заказов: {count(PAID_SQL)}")


BACK = "adm:menu"


def back_kb(*rows):
    return core.kb(*rows, [core.btn("⬅️ В админ-панель", BACK)])


def pager(prefix: str, page: int, total: int) -> list:
    nav = []
    if page > 0:
        nav.append(core.btn("◀️", f"{prefix}:{page - 1}"))
    if (page + 1) * PAGE < total:
        nav.append(core.btn("▶️", f"{prefix}:{page + 1}"))
    return [nav] if nav else []


@router.message(Command("admin", "cancel"))
async def cmd_admin(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
        await message.answer(core.promo(core.WELCOME, uid), reply_markup=core.main_kb())
        return
    await state.clear()
    await message.answer(menu_text(), reply_markup=menu_kb(uid))


@router.callback_query(F.data.startswith("adm:"))
async def admin_button(callback: CallbackQuery, state: FSMContext, bot: Bot):
    uid = callback.from_user.id
    if not is_admin(uid):   # права могли снять, а кнопки в чате остались
        await callback.answer("Нет доступа", show_alert=True)
        return
    _, action, *args = callback.data.split(":")
    if action in ("admins", "addadmin", "deladmin", "data", "export", "import", "rekeys", "rekeys_ok") \
            and not is_owner(uid):
        await callback.answer("Только для главного админа", show_alert=True)
        return
    if action != "send":
        await state.clear()
    await callback.answer()
    show = lambda text, markup: core.show(callback, text, markup)

    if action == "menu":
        await show(menu_text(), menu_kb(uid))
    elif action == "subs":
        await show_subs(callback, int(args[0]))
    elif action == "find":
        await state.set_state(Form.find_user)
        await show("Отправьте Telegram ID или @username клиента.", back_kb())
    elif action == "user":
        await show(*await user_card(int(args[0])))
    elif action in ("block", "unblock"):
        await toggle_block(callback, int(args[0]), action == "block")
    elif action == "blocked":
        await show_blocked(callback, int(args[0]))
    elif action == "cast":
        if broadcast_task and not broadcast_task.done():
            await show("Предыдущая рассылка ещё идёт. Дождитесь отчёта.", back_kb())
            return
        await state.set_state(Form.broadcast)
        await show("Отправьте сообщение для рассылки: текст, фото или видео с подписью.\n"
                   "Альбомы не поддерживаются.\n\n/cancel — отмена.", back_kb())
    elif action == "send":
        await start_broadcast(callback, state, bot, args[0])
    elif action == "admins":
        await show_admins(callback)
    elif action == "addadmin":
        await state.set_state(Form.new_admin)
        await show("Отправьте Telegram ID нового админа (узнать: @userinfobot) "
                   "или @username того, кто уже писал боту.", back_kb())
    elif action == "deladmin":
        core.run("DELETE FROM admins WHERE tg_id=?", int(args[0]))
        await show_admins(callback)
    elif action == "data":
        await show("<b>Файл данных пользователей</b>\n\n"
                   "Клиенты, админы, блокировки, заказы, промокоды и подписки с ключами. "
                   "Копия приходит вам в этот чат раз в сутки. Никому её не пересылайте.",
                   back_kb([core.btn("⬇️ Скачать сейчас", "adm:export")],
                           [core.btn("⬆️ Загрузить файл", "adm:import")],
                           [core.btn("🔑 Восстановить ключи в панели", "adm:rekeys")]))
    elif action == "export":
        note = await sync_panel()
        path = storage.export(core.db, core.DATA_DIR)
        await callback.message.answer_document(FSInputFile(path), caption=f"💾 Данные на сейчас.{note}")
    elif action == "import":
        await state.set_state(Form.upload)
        await show(f"Пришлите файл {storage.FILE_NAME} документом. Существующие записи не изменятся.", back_kb())
    elif action == "rekeys":
        await show("Нужно только после переезда <b>панели Remnawave</b>. Бот создаст в панели "
                   "отсутствующих там клиентов с действующей подпиской из файла данных.",
                   back_kb([core.btn("✅ Восстановить", "adm:rekeys_ok")]))
    elif action == "rekeys_ok":
        await show("Восстанавливаю…", back_kb())
        await show(await restore_keys(), back_kb())


# ============================ ПОДПИСКИ И КЛИЕНТЫ ============================
async def show_subs(callback: CallbackQuery, page: int):
    try:
        subs = await active_subscriptions()
    except core.APIError as e:
        log.warning("список подписок: %s", e)
        await core.show(callback, "⚠️ Панель не ответила. Попробуйте позже.", back_kb())
        return
    page = max(0, min(page, (len(subs) - 1) // PAGE))
    chunk = subs[page * PAGE:(page + 1) * PAGE]
    lines = [f"• {name_of(u['telegramId'])} — до {day(core.parse_iso(u['expireAt']))}" for u in chunk]
    buttons = [[core.btn(f"👤 {u['telegramId']}", f"adm:user:{u['telegramId']}")] for u in chunk]
    await core.show(callback, f"<b>Активные подписки: {len(subs)}</b>\nСначала те, что скоро закончатся.\n\n"
                    + "\n".join(lines), back_kb(*buttons, *pager("adm:subs", page, len(subs))))


async def user_card(tg_id: int):
    try:
        user = await core.panel_user(tg_id)
        if not user:
            sub = "нет"
        elif is_active(user):
            sub = f"активна до {day(core.parse_iso(user['expireAt']))}"
        else:
            sub = "отключена или истекла"
    except core.APIError:
        sub = "неизвестно (панель не ответила)"
    paid = core.one("SELECT COUNT(*) n, COALESCE(SUM(amount),0) s FROM orders WHERE tg_id=? AND status='done'",
                    tg_id)
    blocked = core.one("SELECT 1 FROM blocked WHERE tg_id=?", tg_id) is not None
    text = (f"{name_of(tg_id)}\n\nПодписка: {sub}\nОплат: {paid['n']} на {paid['s']} ₽\n"
            f"Статус: {'🚫 заблокирован' if blocked else '✅ не заблокирован'}")
    rows = []
    if not is_admin(tg_id):
        if blocked:
            rows = [[core.btn("✅ Разблокировать", f"adm:unblock:{tg_id}")],
                    [core.btn("🔁 Отключить VPN ещё раз", f"adm:block:{tg_id}")]]
        else:
            rows = [[core.btn("🚫 Заблокировать", f"adm:block:{tg_id}")]]
    return text, back_kb(*rows)


async def toggle_block(callback: CallbackQuery, tg_id: int, block: bool):
    if is_admin(tg_id):
        await core.show(callback, "Админа заблокировать нельзя.", back_kb())
        return
    async with core.lock:   # чтобы выдача ключа не включила VPN в тот же момент
        if block:
            core.run("INSERT OR IGNORE INTO blocked VALUES(?,?,?)", tg_id, callback.from_user.id, time.time())
        else:
            core.run("DELETE FROM blocked WHERE tg_id=?", tg_id)
        note = await set_panel_access(tg_id, enabled=not block)
    text, markup = await user_card(tg_id)
    await core.show(callback, f"{text}\n\n{note}", markup)


async def show_blocked(callback: CallbackQuery, page: int):
    ids = [r["tg_id"] for r in core.db.execute("SELECT tg_id FROM blocked ORDER BY blocked_at DESC")]
    page = max(0, min(page, (len(ids) - 1) // PAGE))
    buttons = [[core.btn(f"👤 {i}", f"adm:user:{i}")] for i in ids[page * PAGE:(page + 1) * PAGE]]
    lines = "\n".join(f"• {name_of(i)}" for i in ids[page * PAGE:(page + 1) * PAGE]) or "Список пуст."
    await core.show(callback, f"<b>Заблокированные: {len(ids)}</b>\n\n{lines}",
                    back_kb(*buttons, *pager("adm:blocked", page, len(ids))))


@router.message(Form.find_user)
async def got_user(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    tg_id = find_user(message.text)
    if tg_id is None:
        await message.answer("Не нашёл. Пришлите числовой ID или @username.", reply_markup=back_kb())
        return
    await state.clear()
    text, markup = await user_card(tg_id)
    await message.answer(text, reply_markup=markup)


# ============================ АДМИНЫ ============================
async def show_admins(callback: CallbackQuery):
    ids = [r["tg_id"] for r in core.db.execute("SELECT tg_id FROM admins ORDER BY added_at")]
    lines = "\n".join(f"• {name_of(i)}" for i in ids) or "Дополнительных админов нет."
    rows = [[core.btn(f"❌ Удалить {i}", f"adm:deladmin:{i}")] for i in ids]
    await core.show(callback, f"<b>Админы</b>\n\n{lines}",
                    back_kb([core.btn("➕ Добавить админа", "adm:addadmin")], *rows))


@router.message(Form.new_admin)
async def got_admin(message: Message, state: FSMContext, bot: Bot):
    if not is_owner(message.from_user.id):
        await state.clear()
        return
    tg_id = find_user(message.text)
    if tg_id is None:
        await message.answer("Не нашёл. Пришлите числовой ID или @username.", reply_markup=back_kb())
        return
    await state.clear()
    core.run("INSERT OR IGNORE INTO admins VALUES(?,?,?)", tg_id, message.from_user.id, time.time())
    note = ""
    if core.one("SELECT 1 FROM blocked WHERE tg_id=?", tg_id):
        core.run("DELETE FROM blocked WHERE tg_id=?", tg_id)
        note = f"Блокировка снята. {await set_panel_access(tg_id, True)} "
    await message.answer(f"✅ Админ добавлен: {name_of(tg_id)}. {note}", reply_markup=back_kb())
    await core.notify(bot, tg_id, "Вам выданы права админа. Откройте панель: /admin")


# ============================ РАССЫЛКА ============================
@router.message(Form.broadcast)
async def got_broadcast(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.media_group_id:
        await message.answer("Альбом разослать нельзя. Пришлите одно фото или видео.", reply_markup=back_kb())
        return
    try:
        await message.send_copy(message.chat.id)   # предпросмотр
    except (TypeError, TelegramBadRequest):
        await message.answer("Такое сообщение разослать нельзя. Пришлите другое.", reply_markup=back_kb())
        return
    await state.set_state(Form.confirm)
    await state.update_data(message_id=message.message_id)
    await message.answer("Выше — то, что получат клиенты. Кому отправить?",
                         reply_markup=back_kb([core.btn("👥 Всем", "adm:send:all")],
                                              [core.btn("✅ С активной подпиской", "adm:send:active")],
                                              [core.btn("💤 Без подписки", "adm:send:inactive")]))


async def start_broadcast(callback: CallbackQuery, state: FSMContext, bot: Bot, audience: str):
    global broadcast_task
    message_id = (await state.get_data()).get("message_id")
    if await state.get_state() != Form.confirm.state or not message_id:
        await core.show(callback, "Эта рассылка уже не актуальна. Начните заново.", back_kb())
        return
    await state.clear()   # сразу: двойное нажатие не отправит дважды
    ids = [r["tg_id"] for r in core.db.execute(
        "SELECT tg_id FROM users WHERE reachable=1 AND tg_id NOT IN (SELECT tg_id FROM blocked)")]
    if audience != "all":
        try:
            active = {u["telegramId"] for u in await active_subscriptions()}
        except core.APIError:
            await core.show(callback, "⚠️ Панель не ответила, рассылка не начата.", back_kb())
            return
        ids = [i for i in ids if (i in active) == (audience == "active")]
    if broadcast_task and not broadcast_task.done():
        await core.show(callback, "Уже идёт другая рассылка.", back_kb())
        return
    chat_id = callback.message.chat.id
    broadcast_task = asyncio.create_task(send_broadcast(bot, chat_id, message_id, ids))
    await core.show(callback, f"📢 Рассылка началась, получателей: {len(ids)}. Отчёт придёт сюда.", back_kb())


async def send_broadcast(bot: Bot, from_chat: int, message_id: int, ids: list):
    sent = gone = failed = 0
    for tg_id in ids:
        for _ in range(3):
            try:
                await bot.copy_message(tg_id, from_chat, message_id)
                sent += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except TelegramForbiddenError:   # клиент остановил бота
                core.run("UPDATE users SET reachable=0 WHERE tg_id=?", tg_id)
                gone += 1
                break
            except Exception as e:
                log.warning("рассылка %s: %s", tg_id, e)
                failed += 1
                break
        else:
            failed += 1
        await asyncio.sleep(0.05)   # лимит Telegram — около 30 сообщений в секунду
    await core.notify(bot, from_chat,
                      f"📢 Рассылка закончена.\nДоставлено: {sent}\nОстановили бота: {gone}\nОшибки: {failed}")


# ============================ ДАННЫЕ ============================
@router.message(Form.upload, F.document)
async def got_file(message: Message, state: FSMContext, bot: Bot):
    if not is_owner(message.from_user.id):
        await state.clear()
        return
    if message.document.file_size > 20 * 1024 * 1024:
        await message.answer("Файл больше 20 МБ, Telegram не даст боту его скачать. "
                             "Положите его в папку данных на сервере.", reply_markup=back_kb())
        return
    buffer = io.BytesIO()
    await bot.download(message.document, destination=buffer)
    try:
        added = storage.restore(core.db, buffer.getvalue())
    except ValueError as e:
        await message.answer(f"Не загружено: {html.escape(str(e))}", reply_markup=back_kb())
        return
    await state.clear()
    storage.export(core.db, core.DATA_DIR)
    await message.answer(
        f"✅ Загружено.\nКлиентов: {added['users']}, заказов: {added['orders']}, "
        f"админов: {added['admins']}, блокировок: {added['blocked']}, подписок: {added['subscriptions']}.",
        reply_markup=back_kb())


async def restore_keys() -> str:
    """Создаёт в панели клиентов, которые есть в файле данных, но отсутствуют в панели."""
    created = errors = 0
    async with core.lock:
        try:
            squads = await core.squad_ids()
            existing = {u["telegramId"] for u in await all_panel_users()}
        except core.APIError as e:
            log.warning("восстановление: %s", e)
            return "⚠️ Панель не ответила. Попробуйте позже."
        for sub in storage.subscriptions(core.db):
            tg_id = sub["telegramId"]
            if tg_id in existing or core.parse_iso(sub["expireAt"]) <= time.time():
                continue
            body = {k: sub[k] for k in storage.SUB_FIELDS
                    if k not in ("subscriptionUrl", "status") and sub.get(k) is not None}
            body["activeInternalSquads"] = squads
            disabled = sub["status"] == "DISABLED" or is_blocked(tg_id)
            try:
                user = await core.panel("POST", "/users", body)
                created += 1
                if disabled:
                    key = user.get("uuid") or user.get("id")
                    await core.panel("POST", f"/users/{key}/actions/disable")
            except core.APIError as e:
                log.warning("восстановление %s: %s", tg_id, e)
                errors += 1
    return f"🔑 Создано в панели: {created}. Ошибок: {errors}."


async def sync_panel() -> str:
    try:
        storage.save_subscriptions(core.db, await all_panel_users())
        return ""
    except Exception as e:
        log.warning("подписки из панели не обновлены: %s", e)
        return "\n⚠️ Панель не ответила: подписки взяты из прошлого сохранения."


async def backup_loop(bot: Bot):
    """Держит файл данных свежим и раз в сутки присылает копию главному админу."""
    saved_changes, next_sync = -1, 0
    while True:
        try:
            if time.time() >= next_sync:
                next_sync = time.time() + SYNC_EVERY
                await sync_panel()
            # служебные записи (время проверки платежа) тоже считаются — лишняя запись не вредит
            if core.db.total_changes != saved_changes:
                path = storage.export(core.db, core.DATA_DIR)
                saved_changes = core.db.total_changes
                last = core.one("SELECT value FROM meta WHERE key='copy_sent'")
                if core.ADMIN_ID and (not last or time.time() - float(last["value"]) > SEND_COPY_EVERY) \
                        and core.one("SELECT 1 FROM users LIMIT 1"):
                    await bot.send_document(core.ADMIN_ID, FSInputFile(path), disable_notification=True,
                                            caption="💾 Ежедневная копия данных бота")
                    core.run("INSERT OR REPLACE INTO meta VALUES('copy_sent',?)", str(time.time()))
                    saved_changes = core.db.total_changes
        except Exception as e:
            log.warning("резервная копия: %s", e)
        await asyncio.sleep(SAVE_EVERY)
