import asyncio
import logging
import time
import json
import os
import random
from datetime import datetime
from typing import Dict, List, Set, Optional

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.deep_linking import create_start_link
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.client.session.aiohttp import AiohttpSession

# --- CONFIGURATION ---
BOT_TOKEN = "7549028331:AAE7rDdApqFuuyzTZvEZj5bHXtEX0nrx6Hs"
ADMIN_ID = 7793529888
RATE_LIMIT_SECONDS = 60
REQUIRED_CHANNELS = [
    {"name": "Ryh & Iman", "id": "@Ryh_and_Iman", "url": "https://t.me/Ryh_and_Iman"},
    {"name": "Rahmani Tauba", "id": "@rahmanitauba", "url": "https://t.me/rahmanitauba"}
]

# --- LOGGING ---
logging.basicConfig(level=logging.INFO)

# --- STATES ---
class AnonymousStates(StatesGroup):
    waiting_for_message = State()
    waiting_for_reply = State()
    waiting_for_bio = State()
    waiting_for_broadcast = State()

# --- DATABASE (SIMPLE JSON) ---
DB_FILE = "bot_db.json"

def load_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"users": {}, "stats": {"total_messages": 0}}

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

db = load_db()

# --- STORAGE ---
last_message_time: Dict[int, float] = {}

# --- BOT INITIALIZATION (WITH PROXY FOR PYTHONANYWHERE) ---
# PythonAnywhere тегін аккаунты үшін прокси қажет
proxy_url = "http://proxy.server:3128"
session = AiohttpSession(proxy=proxy_url)
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher(storage=MemoryStorage())

# --- ZIKIR LIST ---
ZIKIR_LIST = [
    "Субханаллаһ (Алла пәк)",
    "Әлхамдулиллаһ (Аллаға шүкір)",
    "Аллаһу Әкбар (Алла ұлы)",
    "Лә иләһә илләллаһ (Алладан басқа тәңір жоқ)",
    "Астағфируллаһ (Алладан кешірім өтінемін)",
    "Субханаллаһи уа бихамдиһи (Алла пәк әрі Оған мақтау болсын)",
    "Лә хаулә уа лә қууата иллә билләһ (Алладан басқа күш-қуат иесі жоқ)",
    "Салауат: Аллаһумма салли алә Мухаммад"
]

# --- KAZAKH TEXTS ---
TEXTS = {
    "welcome": (
        "<b>👋 Қош келдіңіз!</b>\n\n"
        "Бұл бот арқылы сіз анонимді хабарламалар алып, оларға жауап бере аласыз. "
        "Сілтемеңізді әлеуметтік желілерде бөлісіп, достарыңыздан хат күтіңіз! 📩\n\n"
        "👤 <b>Сіздің профиліңіз:</b>\n"
        "└ Сипаттама: <i>{bio}</i>\n"
        "└ Тіркелген күні: <code>{joined}</code>\n"
        "└ Зікір еске салу: <b>{zikir_status}</b>\n\n"
        "🔗 <b>Сіздің жеке сілтемеңіз:</b>\n"
        "<code>{link}</code>"
    ),
    "input_prompt": (
        "📝 <b>Аноним хабарлама жіберу</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "👤 <b>Кімге:</b> {receiver_name}\n"
        "💬 <b>Сипаттамасы:</b> <i>{bio}</i>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "✍️ Хабарламаңызды жазыңыз (мәтін, сурет, дауыс немесе видео). "
        "Сіздің жеке басыңыз құпия сақталады! 🔒"
    ),
    "sent_confirmation": "<b>✅ Хабарлама сәтті жіберілді!</b>",
    "receiver_msg_header": "<b>📩 Жаңа аноним хабарлама келді!</b>\n━━━━━━━━━━━━━━━━━━",
    "reply_btn": "↩️ Жауап беру",
    "reply_prompt": "<b>✍️ Жауабыңызды жазыңыз:</b>\n(Жіберуші сіздің кім екеніңізді білмейді)",
    "reply_sent": "<b>✅ Жауабыңыз анонимді түрде жіберілді!</b>",
    "reply_received_header": "<b>📩 Сіздің хабарламаңызға жауап келді!</b>\n━━━━━━━━━━━━━━━━━━",
    "help": (
        "<b>ℹ️ Көмек және нұсқаулық</b>\n\n"
        "• <b>Сілтеме алу:</b> /start командасын басыңыз.\n"
        "• <b>Сипаттама өзгерту:</b> /bio командасы немесе батырма арқылы.\n"
        "• <b>Зікір еске салу:</b> Күнделікті рухани еске салуларды баптау.\n"
        "• <b>Анонимділік:</b> Жіберушінің аты-жөні ешқашан көрсетілмейді.\n\n"
        "🛡 <i>Қауіпсіздік үшін хабарламалар арасында 60 секунд күту керек.</i>"
    ),
    "sub_required": (
        "<b>📢 Ботты пайдалану үшін тіркелу қажет!</b>\n\n"
        "Төмендегі арналарға тіркеліп, «✅ Тіркелдім» батырмасын басыңыз:"
    ),
    "bio_prompt": "<b>✍️ Жаңа сипаттама жазыңыз:</b>\n(Максимум 50 таңба)",
    "bio_success": "<b>✅ Сипаттама жаңартылды!</b>",
    "zikir_reminder_msg": "<b>📿 Күнделікті зікір еске салу</b>\n\nБүгінгі зікір: <i>{zikir}</i>\n\n«Алланы еске алумен жүректер тыныштық табады» (Рағыд сүресі, 28-аят)",
    "zikir_settings_msg": "<b>📿 Зікір еске салу баптаулары</b>\n\nКүнделікті зікір еске салуларды алып тұрғыңыз келе ме?",
    "zikir_on": "✅ Қосулы",
    "zikir_off": "❌ Өшірулі"
}

# --- PROFANITY FILTER ---
ISLAMIC_WHITELIST = ["аллаһ", "алла", "құран", "намаз", "ораза", "рамазан", "дұға", "пайғамбар", "мұхаммед", "бисмиллаһ", "альхамдулиллах", "алхамдулиллах", "иншааллаһ", "иншаллаһ", "машааллаһ", "астағфируллаһ", "әмин", "амин", "иман", "сабыр", "шүкір"]
PROFANITY_LIST = ["қотақ", "ам", "сігіс", "сігу", "көт", "мал", "ақымақ", "оңбаған", "сұмырай", "жезөкше", "көтен"]

def is_message_allowed(text: Optional[str]) -> bool:
    if not text: return True
    text_lower = text.lower()
    for word in ISLAMIC_WHITELIST:
        if word in text_lower: return True
    for word in PROFANITY_LIST:
        if word in text_lower: return False
    return True

# --- UTILS ---
async def check_subscription(user_id: int) -> bool:
    for channel in REQUIRED_CHANNELS:
        try:
            member = await bot.get_chat_member(chat_id=channel["id"], user_id=user_id)
            if member.status in ["left", "kicked"]: return False
        except Exception: return False
    return True

def register_user(user_id: int, username: str):
    uid = str(user_id)
    if uid not in db["users"]:
        db["users"][uid] = {
            "username": username, 
            "bio": "Маған анонимді хабарлама жазыңыз!", 
            "joined": time.strftime("%d.%m.%Y"),
            "zikir_reminder": True
        }
        save_db(db)

# --- KEYBOARDS ---
def get_main_reply_keyboard():
    builder = ReplyKeyboardBuilder()
    builder.button(text="🔗 Менің сілтемем")
    builder.button(text="👤 Профиль")
    builder.button(text="📿 Зікір")
    builder.button(text="✍️ Сипаттама")
    builder.button(text="ℹ️ Көмек")
    builder.adjust(2, 1, 2)
    return builder.as_markup(resize_keyboard=True)

def get_zikir_inline_keyboard(status: bool):
    builder = InlineKeyboardBuilder()
    text = "❌ Өшіру" if status else "✅ Қосу"
    builder.button(text=text, callback_data="toggle_zikir")
    return builder.as_markup()

def get_share_inline_keyboard(link: str):
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Сілтемені бөлісу", url=f"https://t.me/share/url?url={link}&text=Маған анонимді хабарлама жазыңыз!")
    return builder.as_markup()

def get_reply_inline_keyboard(sender_id: int):
    builder = InlineKeyboardBuilder()
    builder.button(text=TEXTS["reply_btn"], callback_data=f"reply_{sender_id}")
    return builder.as_markup()

def get_sub_keyboard(args: str = None):
    builder = InlineKeyboardBuilder()
    for channel in REQUIRED_CHANNELS:
        builder.button(text=f"➕ {channel['name']}", url=channel["url"])
    builder.button(text="✅ Тіркелдім", callback_data=f"check_sub_{args}" if args else "check_sub")
    builder.adjust(1)
    return builder.as_markup()

# --- HANDLERS ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message, command: CommandObject, state: FSMContext):
    user_id = message.from_user.id
    register_user(user_id, message.from_user.username or "Unknown")
    
    if not await check_subscription(user_id):
        await message.answer(TEXTS["sub_required"], reply_markup=get_sub_keyboard(command.args), parse_mode="HTML")
        return

    args = command.args
    if args and args.isdigit():
        receiver_id = int(args)
        if receiver_id == user_id:
            await message.answer("❌ Өзіңізге хабарлама жібере алмайсыз.", reply_markup=get_main_reply_keyboard())
            return
        
        receiver_data = db["users"].get(str(receiver_id), {"bio": "Маған анонимді хабарлама жазыңыз!", "username": "Пайдаланушы"})
        await state.update_data(receiver_id=receiver_id)
        await state.set_state(AnonymousStates.waiting_for_message)
        await message.answer(
            TEXTS["input_prompt"].format(receiver_name=receiver_data.get("username", "Пайдаланушы"), bio=receiver_data['bio']),
            parse_mode="HTML",
            reply_markup=types.ReplyKeyboardRemove()
        )
    else:
        user_data = db["users"].get(str(user_id), {})
        link = await create_start_link(bot, str(user_id), encode=False)
        zikir_status = TEXTS["zikir_on"] if user_data.get("zikir_reminder", True) else TEXTS["zikir_off"]
        await message.answer(
            TEXTS["welcome"].format(link=link, bio=user_data.get("bio", "Жоқ"), joined=user_data.get("joined", "---"), zikir_status=zikir_status),
            parse_mode="HTML",
            reply_markup=get_main_reply_keyboard()
        )

@dp.message(F.text == "🔗 Менің сілтемем")
async def show_link(message: types.Message):
    link = await create_start_link(bot, str(message.from_user.id), encode=False)
    await message.answer(f"<b>🔗 Сіздің анонимді сілтемеңіз:</b>\n<code>{link}</code>", parse_mode="HTML", reply_markup=get_share_inline_keyboard(link))

@dp.message(F.text == "👤 Профиль")
async def show_profile(message: types.Message):
    user_data = db["users"].get(str(message.from_user.id), {})
    link = await create_start_link(bot, str(message.from_user.id), encode=False)
    zikir_status = TEXTS["zikir_on"] if user_data.get("zikir_reminder", True) else TEXTS["zikir_off"]
    await message.answer(
        TEXTS["welcome"].format(link=link, bio=user_data.get("bio", "Жоқ"), joined=user_data.get("joined", "---"), zikir_status=zikir_status),
        parse_mode="HTML",
        reply_markup=get_main_reply_keyboard()
    )

@dp.message(F.text == "📿 Зікір")
async def zikir_settings(message: types.Message):
    user_data = db["users"].get(str(message.from_user.id), {})
    status = user_data.get("zikir_reminder", True)
    await message.answer(TEXTS["zikir_settings_msg"], parse_mode="HTML", reply_markup=get_zikir_inline_keyboard(status))

@dp.callback_query(F.data == "toggle_zikir")
async def toggle_zikir(callback: types.CallbackQuery):
    uid = str(callback.from_user.id)
    current_status = db["users"].get(uid, {}).get("zikir_reminder", True)
    db["users"][uid]["zikir_reminder"] = not current_status
    save_db(db)
    await callback.message.edit_reply_markup(reply_markup=get_zikir_inline_keyboard(not current_status))
    status_text = TEXTS["zikir_on"] if not current_status else TEXTS["zikir_off"]
    await callback.answer(f"Зікір еске салу: {status_text}")

@dp.message(F.text == "✍️ Сипаттама")
@dp.message(Command("bio"))
async def cmd_bio(message: types.Message, state: FSMContext):
    await state.set_state(AnonymousStates.waiting_for_bio)
    await message.answer(TEXTS["bio_prompt"], parse_mode="HTML")

@dp.message(AnonymousStates.waiting_for_bio)
async def process_bio(message: types.Message, state: FSMContext):
    if message.text:
        db["users"][str(message.from_user.id)]["bio"] = message.text[:50]
        save_db(db)
        await message.answer(TEXTS["bio_success"], parse_mode="HTML", reply_markup=get_main_reply_keyboard())
        await state.clear()

@dp.message(F.text == "ℹ️ Көмек")
@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(TEXTS["help"], parse_mode="HTML")

@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if message.from_user.id == ADMIN_ID:
        builder = InlineKeyboardBuilder()
        builder.button(text="📢 Хабарлама жіберу", callback_data="admin_broadcast")
        await message.answer(
            "<b>👨‍💻 Админ панель</b>\n\n👥 Пайдаланушылар: <code>{}</code>\n📊 Хабарламалар: <code>{}</code>".format(len(db["users"]), db["stats"]["total_messages"]),
            reply_markup=builder.as_markup(),
            parse_mode="HTML"
        )

@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(AnonymousStates.waiting_for_broadcast)
    await callback.message.answer("📢 Барлық пайдаланушыларға жіберілетін хабарламаны жазыңыз:")
    await callback.answer()

@dp.message(AnonymousStates.waiting_for_broadcast)
async def process_broadcast(message: types.Message, state: FSMContext):
    count = 0
    for user_id in db["users"]:
        try:
            await message.copy_to(chat_id=int(user_id))
            count += 1
            await asyncio.sleep(0.05)
        except Exception: continue
    await message.answer(f"<b>✅ Хабарлама {count} пайдаланушыға жіберілді.</b>", parse_mode="HTML")
    await state.clear()

@dp.message(AnonymousStates.waiting_for_message)
@dp.message(AnonymousStates.waiting_for_reply)
async def handle_anonymous_content(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    current_state = await state.get_state()
    
    now = time.time()
    if user_id in last_message_time and now - last_message_time[user_id] < RATE_LIMIT_SECONDS:
        await message.answer(TEXTS["rate_limit_error"].format(seconds=int(RATE_LIMIT_SECONDS - (now - last_message_time[user_id]))), parse_mode="HTML")
        return

    if not is_message_allowed(message.text or message.caption):
        await message.answer("<b>⚠️ Хабарламада әдепсіз сөздер бар.</b>\nӨтінеміз, түзетіп қайта жіберіңіз.", parse_mode="HTML")
        return

    data = await state.get_data()
    target_id = data.get("receiver_id") if current_state == AnonymousStates.waiting_for_message else data.get("reply_to_id")
    
    if not target_id:
        await message.answer("<b>❌ Қате орын алды.</b>", parse_mode="HTML")
        await state.clear()
        return

    try:
        header = TEXTS["receiver_msg_header"] if current_state == AnonymousStates.waiting_for_message else TEXTS["reply_received_header"]
        await bot.send_message(target_id, header, parse_mode="HTML")
        await message.copy_to(chat_id=target_id, reply_markup=get_reply_inline_keyboard(user_id))
        
        last_message_time[user_id] = now
        db["stats"]["total_messages"] += 1
        save_db(db)
        
        await message.answer(TEXTS["sent_confirmation"], parse_mode="HTML", reply_markup=get_main_reply_keyboard())
        await state.clear()
    except Exception as e:
        logging.error(f"Send error: {e}")
        await message.answer("<b>❌ Қате орын алды.</b>", parse_mode="HTML", reply_markup=get_main_reply_keyboard())
        await state.clear()

@dp.callback_query(F.data.startswith("check_sub"))
async def handle_check_sub(callback: types.CallbackQuery, state: FSMContext):
    if await check_subscription(callback.from_user.id):
        await callback.message.delete()
        parts = callback.data.split("_")
        args = parts[2] if len(parts) > 2 else None
        
        if args and args.isdigit():
            receiver_id = int(args)
            receiver_data = db["users"].get(str(receiver_id), {"bio": "Маған анонимді хабарлама жазыңыз!", "username": "Пайдаланушы"})
            await state.update_data(receiver_id=receiver_id)
            await state.set_state(AnonymousStates.waiting_for_message)
            await callback.message.answer(
                TEXTS["input_prompt"].format(receiver_name=receiver_data.get("username", "Пайдаланушы"), bio=receiver_data['bio']),
                parse_mode="HTML"
            )
        else:
            user_data = db["users"].get(str(callback.from_user.id), {})
            link = await create_start_link(bot, str(callback.from_user.id), encode=False)
            zikir_status = TEXTS["zikir_on"] if user_data.get("zikir_reminder", True) else TEXTS["zikir_off"]
            await callback.message.answer(
                TEXTS["welcome"].format(link=link, bio=user_data.get("bio", "Жоқ"), joined=user_data.get("joined", "---"), zikir_status=zikir_status),
                parse_mode="HTML",
                reply_markup=get_main_reply_keyboard()
            )
    else:
        await callback.answer(TEXTS["not_subbed_alert"], show_alert=True)

@dp.callback_query(F.data.startswith("reply_"))
async def handle_reply_callback(callback: types.CallbackQuery, state: FSMContext):
    if not await check_subscription(callback.from_user.id):
        await callback.message.answer(TEXTS["sub_required"], reply_markup=get_sub_keyboard(), parse_mode="HTML")
        return
    sender_id = int(callback.data.split("_")[1])
    await state.update_data(reply_to_id=sender_id)
    await state.set_state(AnonymousStates.waiting_for_reply)
    await callback.message.answer(TEXTS["reply_prompt"], parse_mode="HTML")
    await callback.answer()

# --- BACKGROUND TASK FOR ZIKIR ---
async def zikir_reminder_task():
    while True:
        # Еске салу уақыты: Күн сайын сағат 09:00-де (UTC бойынша)
        now = datetime.now()
        if now.hour == 9 and now.minute == 0:
            zikir = random.choice(ZIKIR_LIST)
            count = 0
            for user_id, data in db["users"].items():
                if data.get("zikir_reminder", True):
                    try:
                        await bot.send_message(
                            int(user_id), 
                            TEXTS["zikir_reminder_msg"].format(zikir=zikir),
                            parse_mode="HTML"
                        )
                        count += 1
                        await asyncio.sleep(0.05)
                    except Exception: continue
            logging.info(f"Dhikr reminder sent to {count} users.")
            await asyncio.sleep(60) # Бір минут күту (қайталанбауы үшін)
        await asyncio.sleep(30) # Әр 30 секунд сайын тексеру

async def main():
    # Зікір еске салуды фондық режимде іске қосу
    asyncio.create_task(zikir_reminder_task())
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Bot stopped")
