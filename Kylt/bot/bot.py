import asyncio
import json
import os
from datetime import datetime, timedelta
from typing import Optional

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
    Contact
)

# ==================== НАСТРОЙКИ ====================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "123456789"))  # Telegram ID админа (задаётся install.sh)
DATA_DIR = os.environ.get("KYLT_DATA_DIR", ".")
SERVICES_FILE = os.path.join(DATA_DIR, "services.json")
USERS_DIR = os.path.join(DATA_DIR, "users")
APPOINTMENTS_FILE = os.path.join(DATA_DIR, "appointments.json")
STATS_FILE = os.path.join(DATA_DIR, "stats.json")

os.makedirs(USERS_DIR, exist_ok=True)

# ==================== РАБОТА С ДАННЫМИ ====================
def load_services() -> dict:
    if os.path.exists(SERVICES_FILE):
        with open(SERVICES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def user_file(telegram_id: int) -> str:
    return os.path.join(USERS_DIR, f"{telegram_id}.json")

def load_user(telegram_id: int) -> Optional[dict]:
    path = user_file(telegram_id)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None

def save_user(telegram_id: int, data: dict):
    with open(user_file(telegram_id), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_appointments() -> list:
    if os.path.exists(APPOINTMENTS_FILE):
        with open(APPOINTMENTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_appointments(appointments: list):
    with open(APPOINTMENTS_FILE, "w", encoding="utf-8") as f:
        json.dump(appointments, f, ensure_ascii=False, indent=2)

def load_stats() -> dict:
    if os.path.exists(STATS_FILE):
        with open(STATS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"month": datetime.now().strftime("%Y-%m"), "income": 0, "count": 0}

def save_stats(stats: dict):
    with open(STATS_FILE, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

def add_income(price: int):
    stats = load_stats()
    current_month = datetime.now().strftime("%Y-%m")
    if stats.get("month") != current_month:
        stats = {"month": current_month, "income": 0, "count": 0}
    stats["income"] += price
    stats["count"] += 1
    save_stats(stats)

# ==================== FSM СОСТОЯНИЯ ====================
class AuthStates(StatesGroup):
    waiting_phone = State()
    waiting_password = State()
    waiting_login_password = State()

class BookingStates(StatesGroup):
    choosing_category = State()
    choosing_service = State()
    choosing_date = State()
    choosing_time = State()
    confirming = State()

class AdminStates(StatesGroup):
    main_menu = State()
    moving_appointment = State()
    blocking_user = State()

# ==================== КЛАВИАТУРЫ ====================
def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 Записаться на сеанс"), KeyboardButton(text="📋 Мои записи")],
        ],
        resize_keyboard=True
    )

def contact_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Поделиться номером", request_contact=True)]],
        resize_keyboard=True, one_time_keyboard=True
    )

# ==================== КАТЕГОРИИ УСЛУГ ====================
CATEGORY_NAMES = {
    "laser_epilation_standart": "Лазерная эпиляция (стандарт)",
    "laser_epilation_combo": "Лазерная эпиляция (комбо)",
    "sugaring_waxing_women_standart": "Шугаринг / воск (женский)",
    "eyelash_extensions_and_styling": "Наращивание и styling ресниц",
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

def categories_kb() -> InlineKeyboardMarkup:
    services = load_services()
    buttons = []
    for key, name in CATEGORY_NAMES.items():
        if key in services:
            buttons.append([InlineKeyboardButton(text=name, callback_data=f"cat:{key}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def services_kb(category: str) -> InlineKeyboardMarkup:
    services = load_services()
    cat_data = services.get(category, {})
    buttons = []

    # Собираем все услуги из разных полей категории
    items = []
    if "items" in cat_data:
        items.extend(cat_data["items"])
    for field in ["face", "hair", "around_eyes", "lipolytics", "lips", "botulinum_therapy"]:
        if field in cat_data:
            items.extend(cat_data[field])
    if "complexes" in cat_data:
        items.extend(cat_data["complexes"])

    for idx, item in enumerate(items):
        name = item["name"].strip()
        if "price" in item:
            price = item["price"]
            label = f"{name} — {price} ₽"
        elif "price_min" in item and "price_max" in item:
            label = f"{name} — {item['price_min']}–{item['price_max']} ₽"
        elif "single_price" in item:
            label = f"{name} — от {item['single_price']} ₽"
        else:
            label = name
        buttons.append([InlineKeyboardButton(text=label, callback_data=f"svc:{category}:{idx}")])
    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_categories")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ==================== ХЕЛПЕРЫ ====================
def get_service_info(category: str, idx: int) -> dict:
    services = load_services()
    cat_data = services.get(category, {})
    items = []
    if "items" in cat_data:
        items.extend(cat_data["items"])
    for field in ["face", "hair", "around_eyes", "lipolytics", "lips", "botulinum_therapy"]:
        if field in cat_data:
            items.extend(cat_data[field])
    if "complexes" in cat_data:
        items.extend(cat_data["complexes"])
    if 0 <= idx < len(items):
        return items[idx]
    return {}

def parse_date(text: str) -> Optional[datetime]:
    for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None

def appointment_kb(appt: dict, is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = []
    if appt.get("status") not in ("cancelled",):
        buttons.append([InlineKeyboardButton(text="🔄 Перенести", callback_data=f"move:{appt['id']}")])
        buttons.append([InlineKeyboardButton(text="❌ Отменить", callback_data=f"cancel:{appt['id']}")])
    if is_admin:
        user_id = appt.get("user_id")
        buttons.append([InlineKeyboardButton(text="🚫 Заблокировать клиента", callback_data=f"block:{user_id}")])
    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="my_appointments")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ==================== РОУТЕРЫ ====================
auth_router = Router()
main_router = Router()
booking_router = Router()
admin_router = Router()

# ==================== /start И АУТЕНТИФИКАЦИЯ ====================
@auth_router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = load_user(message.from_user.id)
    if user is None:
        await message.answer(
            "👋 Добро пожаловать в мастерскую <b>Kylt</b>!\n\n"
            "Похоже, вы у нас впервые. Давайте зарегистрируемся.",
            parse_mode="HTML"
        )
        await message.answer(
            "📱 Пожалуйста, поделитесь вашим номером телефона:",
            reply_markup=contact_kb()
        )
        await state.set_state(AuthStates.waiting_phone)
    elif user.get("blocked"):
        await message.answer("⛔ Ваш аккаунт заблокирован. Обратитесь к администратору.")
    else:
        await message.answer(
            f"🔐 Введите ваш пароль для входа:",
            reply_markup=ReplyKeyboardRemove()
        )
        await state.set_state(AuthStates.waiting_login_password)

@auth_router.message(AuthStates.waiting_phone, F.contact)
async def process_contact(message: Message, state: FSMContext):
    phone = message.contact.phone_number
    await state.update_data(phone=phone)
    await message.answer(
        "✅ Номер принят. Теперь придумайте пароль (минимум 4 символа):",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.set_state(AuthStates.waiting_password)

@auth_router.message(AuthStates.waiting_phone)
async def wrong_contact(message: Message):
    await message.answer("Пожалуйста, нажмите на кнопку «📱 Поделиться номером».")

@auth_router.message(AuthStates.waiting_password)
async def process_password(message: Message, state: FSMContext):
    password = message.text.strip()
    if len(password) < 4:
        await message.answer("❌ Пароль слишком короткий. Минимум 4 символа. Попробуйте снова:")
        return
    data = await state.get_data()
    user_data = {
        "telegram_id": message.from_user.id,
        "username": message.from_user.username or "",
        "first_name": message.from_user.first_name or "",
        "phone": data.get("phone", ""),
        "password": password,
        "registered_at": datetime.now().isoformat(),
        "blocked": False
    }
    save_user(message.from_user.id, user_data)
    await state.clear()
    await message.answer(
        "✅ Регистрация успешна! Добро пожаловать в мастерскую <b>Kylt</b>!",
        reply_markup=main_menu_kb(), parse_mode="HTML"
    )

@auth_router.message(AuthStates.waiting_login_password)
async def process_login(message: Message, state: FSMContext):
    user = load_user(message.from_user.id)
    if user and message.text.strip() == user.get("password"):
        await state.clear()
        name = user.get("first_name", "")
        await message.answer(
            f"✅ С возвращением, <b>{name}</b>! Мастерская <b>Kylt</b> к вашим услугам.",
            reply_markup=main_menu_kb(), parse_mode="HTML"
        )
    else:
        await message.answer("❌ Неверный пароль. Попробуйте /start ещё раз.")

# ==================== ОСНОВНОЕ МЕНЮ ====================
@main_router.message(F.text == "📅 Записаться на сеанс")
async def book_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "💆 Выберите категорию услуг:",
        reply_markup=categories_kb()
    )
    await state.set_state(BookingStates.choosing_category)

@main_router.message(F.text == "📋 Мои записи")
async def my_appointments(message: Message, state: FSMContext):
    await state.clear()
    await show_my_appointments(message)

async def show_my_appointments(message_or_callback, user_id: int = None):
    if isinstance(message_or_callback, CallbackQuery):
        user_id = message_or_callback.from_user.id
        send = message_or_callback.message.answer
    else:
        user_id = message_or_callback.from_user.id
        send = message_or_callback.answer

    appointments = [a for a in load_appointments()
                    if a["user_id"] == user_id and a["status"] != "cancelled"]
    if not appointments:
        await send("📭 У вас пока нет активных записей.", reply_markup=main_menu_kb())
        return

    text = "📋 <b>Ваши записи:</b>\n\n"
    buttons = []
    for appt in appointments:
        dt = datetime.fromisoformat(appt["datetime"])
        text += (f"• <b>{appt['service_name']}</b>\n"
                 f"  📅 {dt.strftime('%d.%m.%Y %H:%M')}\n"
                 f"  💰 {appt['price']} ₽\n"
                 f"  ID: <code>{appt['id']}</code>\n\n")
        buttons.append([InlineKeyboardButton(
            text=f"🔄/❌ {appt['service_name'][:20]} ({dt.strftime('%d.%m %H:%M')})",
            callback_data=f"appt_detail:{appt['id']}"
        )])
    buttons.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="main_menu")])
    await send(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")

# ==================== ЗАПИСЬ НА СЕАНС ====================
@booking_router.callback_query(F.data.startswith("cat:"))
async def select_category(callback: CallbackQuery, state: FSMContext):
    category = callback.data.split(":", 1)[1]
    await state.update_data(category=category)
    await callback.message.edit_text(
        f"💅 <b>{CATEGORY_NAMES.get(category, category)}</b>\nВыберите услугу:",
        reply_markup=services_kb(category), parse_mode="HTML"
    )
    await state.set_state(BookingStates.choosing_service)
    await callback.answer()

@booking_router.callback_query(F.data == "back_to_categories")
async def back_to_categories(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("💆 Выберите категорию услуг:", reply_markup=categories_kb())
    await state.set_state(BookingStates.choosing_category)
    await callback.answer()

@booking_router.callback_query(F.data.startswith("svc:"))
async def select_service(callback: CallbackQuery, state: FSMContext):
    _, category, idx = callback.data.split(":")
    service = get_service_info(category, int(idx))
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return

    price = service.get("price") or service.get("single_price") or service.get("price_min", 0)
    await state.update_data(
        service_name=service["name"].strip(),
        price=price,
        category=category
    )
    await callback.message.edit_text(
        f"✅ Вы выбрали: <b>{service['name'].strip()}</b>\n💰 Стоимость: {price} ₽\n\n"
        f"📅 Введите дату записи в формате <code>ДД.ММ.ГГГГ</code> (например, 25.12.2026):",
        parse_mode="HTML"
    )
    await state.set_state(BookingStates.choosing_date)
    await callback.answer()

@booking_router.message(BookingStates.choosing_date)
async def process_date(message: Message, state: FSMContext):
    dt = parse_date(message.text.strip())
    if dt is None:
        await message.answer("❌ Неверный формат. Используйте ДД.ММ.ГГГГ:")
        return
    if dt < datetime.now():
        await message.answer("❌ Нельзя записаться в прошлое. Введите дату заново:")
        return
    await state.update_data(date=dt.isoformat())
    await message.answer(
        "🕐 Введите время в формате <code>ЧЧ:ММ</code> (например, 14:30):"
    )
    await state.set_state(BookingStates.choosing_time)

@booking_router.message(BookingStates.choosing_time)
async def process_time(message: Message, state: FSMContext):
    try:
        h, m = map(int, message.text.strip().split(":"))
        if not (0 <= h < 24 and 0 <= m < 60):
            raise ValueError
    except Exception:
        await message.answer("❌ Неверный формат времени. Используйте ЧЧ:ММ:")
        return
    data = await state.get_data()
    date = datetime.fromisoformat(data["date"])
    full_dt = date.replace(hour=h, minute=m)
    await state.update_data(datetime=full_dt.isoformat())

    text = (
        f"📝 <b>Подтверждение записи:</b>\n\n"
        f"💆 Услуга: <b>{data['service_name']}</b>\n"
        f"📅 Дата: <b>{full_dt.strftime('%d.%m.%Y')}</b>\n"
        f"🕐 Время: <b>{full_dt.strftime('%H:%M')}</b>\n"
        f"💰 Стоимость: <b>{data['price']} ₽</b>\n\n"
        f"Подтвердить запись?"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_booking")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking")]
    ])
    await message.answer(text, reply_markup=kb, parse_mode="HTML")
    await state.set_state(BookingStates.confirming)

@booking_router.callback_query(F.data == "confirm_booking", StateFilter(BookingStates.confirming))
async def confirm_booking(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    appointments = load_appointments()
    appt_id = f"A{len(appointments)+1}_{int(datetime.now().timestamp())}"
    new_appt = {
        "id": appt_id,
        "user_id": callback.from_user.id,
        "username": callback.from_user.username or "",
        "first_name": callback.from_user.first_name or "",
        "service_name": data["service_name"],
        "category": data["category"],
        "price": data["price"],
        "datetime": data["datetime"],
        "status": "confirmed",
        "created_at": datetime.now().isoformat(),
        "reminders_sent": []
    }
    appointments.append(new_appt)
    save_appointments(appointments)
    add_income(data["price"])
    await state.clear()
    dt = datetime.fromisoformat(data["datetime"])
    await callback.message.edit_text(
        f"✅ <b>Вы успешно записаны!</b>\n\n"
        f"💆 {data['service_name']}\n"
        f"📅 {dt.strftime('%d.%m.%Y в %H:%M')}\n"
        f"💰 {data['price']} ₽\n\n"
        f"Мы пришлём вам напоминания перед сеансом.",
        reply_markup=main_menu_kb(), parse_mode="HTML"
    )
    await callback.answer()

@booking_router.callback_query(F.data == "cancel_booking", StateFilter(BookingStates.confirming))
async def cancel_booking(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Запись отменена.", reply_markup=main_menu_kb())
    await callback.answer()

# ==================== УПРАВЛЕНИЕ СВОИМИ ЗАПИСЯМИ ====================
@main_router.callback_query(F.data.startswith("appt_detail:"))
async def appt_detail(callback: CallbackQuery):
    appt_id = callback.data.split(":", 1)[1]
    appt = next((a for a in load_appointments() if a["id"] == appt_id), None)
    if not appt:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    dt = datetime.fromisoformat(appt["datetime"])
    text = (
        f"📋 <b>Детали записи:</b>\n\n"
        f"💆 Услуга: <b>{appt['service_name']}</b>\n"
        f"📅 Дата: <b>{dt.strftime('%d.%m.%Y в %H:%M')}</b>\n"
        f"💰 Стоимость: <b>{appt['price']} ₽</b>\n"
        f"🆔 ID: <code>{appt['id']}</code>"
    )
    await callback.message.edit_text(text, reply_markup=appointment_kb(appt), parse_mode="HTML")
    await callback.answer()

@main_router.callback_query(F.data.startswith("cancel:"))
async def cancel_appointment(callback: CallbackQuery):
    appt_id = callback.data.split(":", 1)[1]
    appointments = load_appointments()
    for a in appointments:
        if a["id"] == appt_id and a["user_id"] == callback.from_user.id:
            a["status"] = "cancelled"
            break
    save_appointments(appointments)
    await callback.message.edit_text("❌ Запись отменена.", reply_markup=main_menu_kb())
    await callback.answer()

@main_router.callback_query(F.data.startswith("move:"))
async def move_appointment(callback: CallbackQuery, state: FSMContext):
    appt_id = callback.data.split(":", 1)[1]
    await state.update_data(moving_appt_id=appt_id)
    await callback.message.edit_text(
        "🔄 Введите новую дату в формате <code>ДД.ММ.ГГГГ</code>:"
    )
    await state.set_state(AdminStates.moving_appointment)
    await callback.answer()

@main_router.message(AdminStates.moving_appointment)
async def process_move_date(message: Message, state: FSMContext):
    dt = parse_date(message.text.strip())
    if dt is None:
        await message.answer("❌ Неверный формат даты. Попробуйте снова:")
        return
    await state.update_data(new_date=dt.isoformat())
    await message.answer("🕐 Введите новое время в формате <code>ЧЧ:ММ</code>:")

# Перехват времени для переноса (используем отдельный хендлер через фильтр состояния)
@main_router.message(StateFilter(AdminStates.moving_appointment), F.text.contains(":"))
async def process_move_time(message: Message, state: FSMContext):
    try:
        h, m = map(int, message.text.strip().split(":"))
        if not (0 <= h < 24 and 0 <= m < 60):
            raise ValueError
    except Exception:
        await message.answer("❌ Неверный формат времени:")
        return
    data = await state.get_data()
    new_date = datetime.fromisoformat(data["new_date"]).replace(hour=h, minute=m)
    appointments = load_appointments()
    for a in appointments:
        if a["id"] == data["moving_appt_id"] and a["user_id"] == message.from_user.id:
            a["datetime"] = new_date.isoformat()
            a["reminders_sent"] = []
            break
    save_appointments(appointments)
    await state.clear()
    await message.answer(
        f"✅ Запись перенесена на <b>{new_date.strftime('%d.%m.%Y в %H:%M')}</b>.",
        reply_markup=main_menu_kb(), parse_mode="HTML"
    )

# ==================== АДМИН МЕНЮ ====================
@admin_router.message(Command("admin"))
async def admin_menu(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔ Доступ запрещён.")
        return
    stats = load_stats()
    appointments = load_appointments()
    pending = [a for a in appointments if a["status"] == "confirmed"]
    text = (
        f"🛠 <b>Панель администратора</b>\n\n"
        f"📊 Статистика за <b>{stats['month']}</b>:\n"
        f"  💰 Ожидаемый доход: <b>{stats['income']} ₽</b>\n"
        f"  📋 Кол-во записей: <b>{stats['count']}</b>\n\n"
        f"📅 Активных записей: <b>{len(pending)}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Все записи", callback_data="admin_all_appts")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users")],
        [InlineKeyboardButton(text="🔄 Сбросить статистику", callback_data="admin_reset_stats")],
    ])
    await message.answer(text, reply_markup=kb, parse_mode="HTML")

@admin_router.callback_query(F.data == "admin_all_appts")
async def admin_all_appts(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔", show_alert=True); return
    appointments = [a for a in load_appointments() if a["status"] == "confirmed"]
    if not appointments:
        await callback.message.edit_text("📭 Активных записей нет.", reply_markup=main_menu_kb())
        await callback.answer(); return
    appointments.sort(key=lambda x: x["datetime"])
    buttons = []
    for a in appointments[:30]:
        dt = datetime.fromisoformat(a["datetime"])
        buttons.append([InlineKeyboardButton(
            text=f"{dt.strftime('%d.%m %H:%M')} — {a['first_name']} — {a['service_name'][:15]}",
            callback_data=f"admin_appt:{a['id']}"
        )])
    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_back")])
    await callback.message.edit_text(
        "📋 <b>Все ожидаемые записи:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML"
    )
    await callback.answer()

@admin_router.callback_query(F.data.startswith("admin_appt:"))
async def admin_appt_detail(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔", show_alert=True); return
    appt_id = callback.data.split(":", 1)[1]
    appt = next((a for a in load_appointments() if a["id"] == appt_id), None)
    if not appt:
        await callback.answer("Не найдено", show_alert=True); return
    dt = datetime.fromisoformat(appt["datetime"])
    text = (
        f"📋 <b>Запись:</b>\n\n"
        f"👤 Клиент: <b>{appt.get('first_name', '')}</b> (@{appt.get('username', '')})\n"
        f"💆 Услуга: <b>{appt['service_name']}</b>\n"
        f"📅 Дата: <b>{dt.strftime('%d.%m.%Y в %H:%M')}</b>\n"
        f"💰 Стоимость: <b>{appt['price']} ₽</b>\n"
        f"🆔 ID: <code>{appt['id']}</code>"
    )
    await callback.message.edit_text(text, reply_markup=appointment_kb(appt, is_admin=True), parse_mode="HTML")
    await callback.answer()

@admin_router.callback_query(F.data.startswith("block:"))
async def block_user(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔", show_alert=True); return
    user_id = int(callback.data.split(":", 1)[1])
    user = load_user(user_id)
    if user:
        user["blocked"] = True
        save_user(user_id, user)
        await callback.message.answer(f"🚫 Пользователь {user_id} заблокирован.")
    await callback.answer()

@admin_router.callback_query(F.data == "admin_reset_stats")
async def reset_stats(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔", show_alert=True); return
    save_stats({"month": datetime.now().strftime("%Y-%m"), "income": 0, "count": 0})
    await callback.message.edit_text("✅ Статистика сброшена.", reply_markup=main_menu_kb())
    await callback.answer()

@admin_router.callback_query(F.data == "admin_users")
async def admin_users(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔", show_alert=True); return
    users = []
    for fname in os.listdir(USERS_DIR):
        if fname.endswith(".json"):
            with open(os.path.join(USERS_DIR, fname), "r", encoding="utf-8") as f:
                users.append(json.load(f))
    text = f"👥 <b>Всего пользователей: {len(users)}</b>\n\n"
    for u in users[:20]:
        status = "🚫" if u.get("blocked") else "✅"
        text += f"{status} {u.get('first_name', '')} (@{u.get('username', '')}) — {u.get('phone', '')}\n"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_back")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@admin_router.callback_query(F.data == "admin_back")
async def admin_back(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔", show_alert=True); return
    await admin_menu(callback.message)
    await callback.answer()

@main_router.callback_query(F.data == "main_menu")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("🏠 Главное меню:", reply_markup=main_menu_kb())
    await callback.answer()

# ==================== НАПОМИНАНИЯ ====================
async def reminder_loop(bot: Bot):
    await asyncio.sleep(10)
    while True:
        try:
            now = datetime.now()
            appointments = load_appointments()
            changed = False
            for appt in appointments:
                if appt["status"] != "confirmed":
                    continue
                dt = datetime.fromisoformat(appt["datetime"])
                delta = dt - now
                hours_left = delta.total_seconds() / 3600
                days_left = delta.days
                user_id = appt["user_id"]
                sent = appt.get("reminders_sent", [])

                # За 7 дней — 1 раз в день
                if 6 <= days_left <= 7 and "7d" not in sent:
                    await bot.send_message(
                        user_id,
                        f"🔔 Напоминание: через 7 дней ({dt.strftime('%d.%m.%Y в %H:%M')}) "
                        f"вас ждём на процедуру «{appt['service_name']}» в мастерской Kylt!"
                    )
                    sent.append("7d"); appt["reminders_sent"] = sent; changed = True

                # За 3 дня — утром и вечером
                if days_left == 3:
                    if now.hour >= 9 and "3d_morning" not in sent:
                        await bot.send_message(user_id, f"🌅 Доброе утро! Через 3 дня ждём вас на «{appt['service_name']}».")
                        sent.append("3d_morning"); changed = True
                    if now.hour >= 19 and "3d_evening" not in sent:
                        await bot.send_message(user_id, f"🌆 Добрый вечер! Напоминаем: через 3 дня — «{appt['service_name']}».")
                        sent.append("3d_evening"); changed = True

                # За 1 день — утро, день, вечер
                if days_left == 1:
                    if now.hour >= 9 and "1d_morning" not in sent:
                        await bot.send_message(user_id, f"☀️ Завтра в {dt.strftime('%H:%M')} — «{appt['service_name']}»!")
                        sent.append("1d_morning"); changed = True
                    if now.hour >= 13 and "1d_day" not in sent:
                        await bot.send_message(user_id, f"🕐 День X близко! Завтра ждём вас на «{appt['service_name']}».")
                        sent.append("1d_day"); changed = True
                    if now.hour >= 19 and "1d_evening" not in sent:
                        await bot.send_message(user_id, f"🌙 Напоминаем: завтра в {dt.strftime('%H:%M')} — мастерская Kylt.")
                        sent.append("1d_evening"); changed = True

                # День записи — утром
                if 0 <= delta.total_seconds() <= 12*3600 and "today" not in sent and now.hour >= 8:
                    await bot.send_message(user_id, f"✨ Сегодня в {dt.strftime('%H:%M')} ждём вас! Мастерская Kylt.")
                    sent.append("today"); changed = True

            if changed:
                save_appointments(appointments)
        except Exception as e:
            print("Reminder error:", e)
        await asyncio.sleep(3600)  # проверка каждый час

# ==================== ЗАПУСК ====================
async def main():
    bot = Bot(token=BOT_TOKEN)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    dp.include_routers(auth_router, booking_router, main_router, admin_router)

    asyncio.create_task(reminder_loop(bot))

    print("✅ Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())