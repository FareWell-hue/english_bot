# bot.py
import asyncio
import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, BotCommand
)
from aiogram.types import FSInputFile
from dotenv import load_dotenv

# === Настройки и инициализация ===
load_dotenv()

ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

BOT_TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(BOT_TOKEN)
dp = Dispatcher()
router = Router()
dp.include_router(router)

TZ_NAME = "Europe/Berlin"  
try:
    TZ = ZoneInfo(TZ_NAME)
except ZoneInfoNotFoundError:
    TZ = ZoneInfo("UTC")  # запасной вариант, если базы нет
SUBS_FILE = "subscribers.json"
PREMIUM_FILE = "premium.json"


# === Утилиты для подписчиков ===
def load_subs() -> set:
    if not os.path.exists(SUBS_FILE):
        return set()
    try:
        with open(SUBS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data) if isinstance(data, list) else set()
    except Exception:
        return set()

def save_subs(subs: set) -> None:
    with open(SUBS_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(subs)), f, ensure_ascii=False, indent=2)
        
def load_premium() -> set:
    if not os.path.exists(PREMIUM_FILE):
        return set()
    try:
        with open(PREMIUM_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data) if isinstance(data, list) else set()
    except Exception:
        return set()

def save_premium(p: set) -> None:
    with open(PREMIUM_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(p)), f, ensure_ascii=False, indent=2)


# === Простейший учебный контент ===
WORDS = [
    {
        "word": "to improve",
        "ipa": "/ɪmˈpruːv/",
        "ru": "улучшать",
        "ex_en": "Reading every day can improve your vocabulary.",
        "ex_ru": "Ежедневное чтение может улучшить твой словарный запас.",
    },
    {
        "word": "to achieve",
        "ipa": "/əˈtʃiːv/",
        "ru": "достигать",
        "ex_en": "You can achieve fluency by practicing a little every day.",
        "ex_ru": "Ты можешь достичь беглости, занимаясь понемногу каждый день.",
    },
    {
        "word": "confident",
        "ipa": "/ˈkɒn.fɪ.dənt/",
        "ru": "уверенный",
        "ex_en": "Speaking more makes you feel confident.",
        "ex_ru": "Чем больше говоришь, тем увереннее себя чувствуешь.",
    },
]

def today_card() -> str:
    # Берём «карту дня» по номеру даты — без хранения состояния
    idx = datetime.now(TZ).toordinal() % len(WORDS)
    w = WORDS[idx]
    return (
        "⭐ Word of the Day\n"
        f"{w['word']} — {w['ru']}\n"
        f"{w['ipa']}\n\n"
        f"Example: {w['ex_en']}\n"
        f"Пример: {w['ex_ru']}"
    )
    
def premium_card() -> str:
    return (
        "🌟 Premium add-on\n"
        "🎯 Mini-drill: Make a sentence with “to improve”.\n"
        "Tip: Use present simple or modal (can/should) — 7–10 words."
    )
# Путь к аудиофайлам

AUDIO_DIR = "audio"

def audio_path_for_today() -> str | None:
    idx = datetime.now(TZ).toordinal() % len(WORDS)
    # Берём последнее слово из поля "word" и делаем его именем файла
    # Примеры: "to improve" -> "improve.mp3", "confident" -> "confident.mp3"
    base = WORDS[idx]["word"].split()[-1].lower()
    path = os.path.join(AUDIO_DIR, f"{base}.mp3")
    return path if os.path.exists(path) else None



# === Клавиатура под стартом ===
def main_kb(subscribed: bool) -> ReplyKeyboardMarkup:
    """
    Постоянная панель под строкой ввода.
    Теперь показывает активный статус Премиума.
    """
    user_id = None
    # Попробуем получить ID текущего пользователя (если доступен через контекст)
    try:
        import contextvars
        user = contextvars.copy_context().get("event_from_user")
        user_id = getattr(user, "id", None)
    except Exception:
        pass

    # проверим премиум-статус
    has_premium = False
    if user_id:
        try:
            has_premium = user_id in load_premium()
        except Exception:
            pass

    # текст кнопки в зависимости от статуса
    premium_text = "🌟 Премиум (активен)" if has_premium else "🌟 Премиум"

    if subscribed:
        first = [KeyboardButton(text="🧩 Слово дня"), KeyboardButton(text=premium_text)]
        second = [KeyboardButton(text="✅ Подписаны"), KeyboardButton(text="❌ Отписаться")]
    else:
        first = [KeyboardButton(text="🧩 Слово дня"), KeyboardButton(text=premium_text)]
        second = [KeyboardButton(text="📬 Подписаться"), KeyboardButton(text="ℹ️ Помощь")]

    return ReplyKeyboardMarkup(keyboard=[first, second], resize_keyboard=True, one_time_keyboard=False)



def ask_premium_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 Запросить премиум", callback_data="ask_premium")]
    ])


def test_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📬 Подписаться на ежедневные уроки", callback_data="subscribe")],
        [InlineKeyboardButton(text="❌ Отписаться", callback_data="unsubscribe")],
    ])

# === Хэндлеры ===
@router.message(CommandStart())
async def start(message: Message):
    subs = load_subs()
    is_sub = message.from_user.id in subs
    await message.answer(
        "Привет! Я помогу учить английский по 3 минуты в день 🌿\n"
        "Нажми кнопку ниже, чтобы сразу начать:",
        reply_markup=main_kb(is_sub)
    )
    

@router.message(Command("send_today"))
async def send_today_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return
    subs = load_subs()
    prems = load_premium()
    base_text = "🌿 Daily English\n\n" + today_card()
    extra_text = premium_card()
    audio_path = audio_path_for_today()

    ok, fail = 0, 0
    for uid in list(subs):
        try:
            # всем подписчикам — базовая карточка
            await bot.send_message(uid, base_text)
            # премиумам — надстройка + (если есть) аудио
            if uid in prems:
                await bot.send_message(uid, extra_text)
                if audio_path:
                    await bot.send_audio(uid, FSInputFile(audio_path), caption="🎧 Pronunciation")
            ok += 1
        except Exception:
            fail += 1
    await message.answer(f"Готово. Отправлено: {ok}, ошибок: {fail}.")



@router.message(F.text == "🌟 Премиум")
async def on_premium_btn(message: Message):
    # если у пользователя уже есть премиум — сразу даём материал
    if message.from_user.id in load_premium():
        await message.answer(premium_card(), reply_markup=main_kb(True))
        return

    # если премиума нет — объясняем и предлагаем запросить
    txt = (
        "🌟 *Премиум-доступ*\n\n"
        "— Ежедневные доп. задания\n"
        "— 🎧 Произношение (аудио)\n"
        "— Мини-грамматика и тренажёры\n\n"
        "Нажми кнопку ниже, и я подключу тебя вручную."
    )
    await message.answer(txt, reply_markup=ask_premium_kb(), parse_mode="Markdown")
    
@router.message(Command("kb"))
async def kb_cmd(message: Message):
    await message.answer(
        "Тест клавиатуры: должна появиться ПОД этим сообщением 👇",
        reply_markup=test_kb()
    )

@router.message(F.text == "🧩 Слово дня")
async def on_word_btn(message: Message):
    await word_cmd(message)

@router.message(F.text == "ℹ️ Помощь")
async def on_help_btn(message: Message):
    await help_cmd(message)

@router.message(F.text == "📬 Подписаться")
async def on_subscribe_btn(message: Message):
    subs = load_subs()
    if message.from_user.id in subs:
        await message.answer("Вы уже подписаны 😊", reply_markup=main_kb(True))
        return
    subs.add(message.from_user.id); save_subs(subs)
    await message.answer("Готово! Буду присылать уроки каждый день в 09:00.", reply_markup=main_kb(True))

@router.message(F.text == "❌ Отписаться")
async def on_unsubscribe_btn(message: Message):
    subs = load_subs()
    if message.from_user.id in subs:
        subs.remove(message.from_user.id); save_subs(subs)
        await message.answer("Вы отключили ежедневные сообщения.", reply_markup=main_kb(False))
    else:
        await message.answer("Вы и так не подписаны.", reply_markup=main_kb(False))

@router.message(F.text == "✅ Подписаны")
async def on_already_subscribed(message: Message):
    await message.answer("Вы уже на рассылке 🌿", reply_markup=main_kb(True))

@router.message(Command("help"))
async def help_cmd(message: Message):
    subs = load_subs()
    is_sub = message.from_user.id in subs
    await message.answer("Напиши /word — пришлю слово дня 😊", reply_markup=main_kb(is_sub))


@router.message(Command("myid"))
async def myid_cmd(message: Message):
    await message.answer(f"Ваш ID: {message.from_user.id}")


@router.message(Command("word"))
async def word_cmd(message: Message):
    await message.answer(today_card())

@router.message(Command("premium_add"))
async def premium_add_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.strip().split()
    # Варианты:
    # 1) /premium_add 123456789
    # 2) /premium_add  (и при этом команда отправлена ответом на сообщение пользователя)
    target_id = None
    if len(parts) >= 2 and parts[1].isdigit():
        target_id = int(parts[1])
    elif message.reply_to_message:
        target_id = message.reply_to_message.from_user.id

    if not target_id:
        await message.answer("Использование:\n/premium_add <user_id>\nили отправьте команду ответом на сообщение пользователя.")
        return

    p = load_premium()
    p.add(target_id)
    save_premium(p)
    await message.answer(f"✅ Пользователь {target_id} добавлен в премиум.")

@router.message(Command("premium_remove"))
async def premium_remove_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.strip().split()
    target_id = None
    if len(parts) >= 2 and parts[1].isdigit():
        target_id = int(parts[1])
    elif message.reply_to_message:
        target_id = message.reply_to_message.from_user.id

    if not target_id:
        await message.answer("Использование:\n/premium_remove <user_id>\nили ответом на сообщение пользователя.")
        return

    p = load_premium()
    if target_id in p:
        p.remove(target_id)
        save_premium(p)
        await message.answer(f"❎ Пользователь {target_id} удалён из премиум.")
    else:
        await message.answer("Этот пользователь не в премиуме.")

@router.message(Command("premium_list"))
async def premium_list_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return
    p = sorted(list(load_premium()))
    if not p:
        await message.answer("Список премиум-пользователей пуст.")
    else:
        await message.answer("Премиум:\n" + "\n".join(str(x) for x in p))


def premium_card() -> str:
    return (
        "🌟 Premium add-on\n"
        "Mini-drill: Make a sentence with “to improve”.\n"
        "Tip: Use present simple or modal (can/should) — 7–10 words."
    )

@router.message(Command("premium"))
async def premium_cmd(message: Message):
    p = load_premium()
    if message.from_user.id in p:
        await message.answer(premium_card())
    else:
        await message.answer("Это сообщение доступно премиум-подписчикам. Напишите «Хочу премиум», и вас подключат.")


@router.message(Command("send_today"))
async def send_today_cmd(message: Message):
    # Проверяем, что пишет админ
    if not is_admin(message.from_user.id):
        return
    subs = load_subs()
    prems = load_premium()
    base_text = "🌿 Daily English\n\n" + today_card()
    extra_text = premium_card()
    audio_path = audio_path_for_today()

    ok, fail = 0, 0
    for uid in list(subs):
        try:
            # Всем подписчикам — базовая карточка
            await bot.send_message(uid, base_text)
            # Премиумам — доп. часть и аудио
            if uid in prems:
                await bot.send_message(uid, extra_text)
                if audio_path:
                    from aiogram.types import FSInputFile
                    await bot.send_audio(uid, FSInputFile(audio_path), caption="🎧 Pronunciation")
            ok += 1
        except Exception:
            fail += 1

    await message.answer(f"Готово! Отправлено {ok}, ошибок: {fail}.")




@router.callback_query(F.data == "noop")
async def on_noop(cb: CallbackQuery):
    await cb.answer()

@router.callback_query(F.data == "ask_premium")
async def on_ask_premium(cb: CallbackQuery):
    # уведомим админов в личку
    for admin_id in ADMIN_IDS:
        try:
            u = cb.from_user
            mention = f"{u.first_name or 'user'} (@{u.username}) id={u.id}"
            await bot.send_message(admin_id, f"🔔 Запрос премиума от {mention}")
        except Exception:
            pass

    await cb.answer("Запрос отправлен. Я скоро подключу премиум 😊", show_alert=True)
    # и ответим в чате
    await cb.message.answer("Запрос премиума отправлен администратору. Ожидайте подтверждение.")


@router.callback_query(F.data == "subscribe")
async def on_subscribe(cb: CallbackQuery):
    subs = load_subs()
    if cb.from_user.id in subs:
        await cb.answer("Вы уже подписаны 😊")
        return
    subs.add(cb.from_user.id)
    save_subs(subs)
    await cb.answer("Готово! Буду присылать уроки каждый день в 09:00.")
    # теперь клавиатура для подписанного
    await cb.message.edit_reply_markup(reply_markup=main_kb(True))

@router.callback_query(F.data == "unsubscribe")
async def on_unsubscribe(cb: CallbackQuery):
    subs = load_subs()
    if cb.from_user.id not in subs:
        await cb.answer("Вы и так не подписаны.")
        # на всякий случай покажем клавиатуру для неподписанного
        await cb.message.edit_reply_markup(reply_markup=main_kb(False))
        return
    subs.remove(cb.from_user.id)
    save_subs(subs)
    await cb.answer("Вы отключили ежедневные сообщения. Жаль расставаться!")
    # клавиатура для неподписанного
    await cb.message.edit_reply_markup(reply_markup=main_kb(False))

# === Простейший планировщик без сторонних библиотек ===
def seconds_until(hour: int, minute: int = 0) -> float:
    now = datetime.now(TZ)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()

async def daily_broadcast():
    await asyncio.sleep(seconds_until(9, 0))  # как и было
    while True:
        subs = load_subs()
        prems = load_premium()
        base_text = "🌿 Daily English\n\n" + today_card()
        extra_text = premium_card()
        audio_path = audio_path_for_today()

        for uid in list(subs):
            try:
                await bot.send_message(uid, base_text)
                if uid in prems:
                    await bot.send_message(uid, extra_text)
                    if audio_path:
                        await bot.send_audio(uid, FSInputFile(audio_path), caption="🎧 Pronunciation")
            except Exception:
                pass

        await asyncio.sleep(24 * 60 * 60)


async def main():
    # Устанавливаем список доступных команд
    await bot.set_my_commands([
        BotCommand(command="start", description="Начать"),
        BotCommand(command="help", description="Помощь"),
        BotCommand(command="word", description="Слово дня"),
        BotCommand(command="premium", description="Премиум-урок"),
        BotCommand(command="send_today", description="(Админ) Разослать урок сейчас"),
    ])

    asyncio.create_task(daily_broadcast())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
