import random
import asyncio
import aiosqlite
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.utils.deep_linking import create_start_link

import config # Файл с твоим TOKEN, ADMIN_IDS и PAYMENT_TOKEN

router = Router()
DB_PATH = "bot_database.db"
PHOTO_URL = "https://iili.io/BDvno0v.jpg"

# =========================================================
# БАЗА ДАННЫХ
# =========================================================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, name TEXT, cookies INTEGER DEFAULT 2000, 
            last_fenix TEXT, lang TEXT DEFAULT 'ru')""")
        await db.execute("""CREATE TABLE IF NOT EXISTS quests (
            user_id INTEGER PRIMARY KEY, daily_game INTEGER DEFAULT 0,
            weekly_mines INTEGER DEFAULT 0, weekly_cubes INTEGER DEFAULT 0)""")
        await db.commit()

async def get_data(u_id, name="Игрок"):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        u = await (await db.execute("SELECT * FROM users WHERE user_id=?", (u_id,))).fetchone()
        if not u:
            await db.execute("INSERT INTO users (user_id, name) VALUES (?, ?)", (u_id, name))
            await db.execute("INSERT INTO quests (user_id) VALUES (?)", (u_id,))
            await db.commit()
            u = await (await db.execute("SELECT * FROM users WHERE user_id=?", (u_id,))).fetchone()
        
        cursor = await db.execute("SELECT rank FROM (SELECT user_id, RANK() OVER (ORDER BY cookies DESC) as rank FROM users) WHERE user_id = ?", (u_id,))
        r = await cursor.fetchone()
        q = await (await db.execute("SELECT * FROM quests WHERE user_id=?", (u_id,))).fetchone()
        return dict(u), dict(q), r[0] if r else "?"

# =========================================================
# ГЛАВНОЕ МЕНЮ (2 СТОЛБЦА, 4 РЯДА)
# =========================================================
async def main_kb(u_id):
    kb = InlineKeyboardBuilder()
    btns = [
        ("🎮 Игры", "games_menu"), ("📜 Квесты", "quests_menu"),
        ("👥 Рефы", "ref_menu"), ("⚙️ Настройки", "settings_menu"),
        ("💎 Донат", "buy_cookies"), ("🆘 Саппорт", "url:https://t.me/webFenix"),
        ("📢 Канал", "url:https://t.me/qfenixqa")
    ]
    for text, data in btns:
        if data.startswith("url:"):
            kb.add(InlineKeyboardButton(text=text, url=data[4:]))
        else:
            kb.add(InlineKeyboardButton(text=text, callback_data=data))
    
    if u_id in config.ADMIN_IDS:
        kb.add(InlineKeyboardButton(text="🛠 Админка", callback_data="admin_main"))
    
    kb.adjust(2)
    return kb.as_markup()

@router.message(F.text == "/start")
async def cmd_start(message: Message):
    u, _, rank = await get_data(message.from_user.id, message.from_user.full_name)
    txt = (f"👤 <b>Ник:</b> {u['name']}\n🆔 <b>ID:</b> <code>{u['user_id']}</code>\n"
           f"📊 <b>Рейтинг:</b> #{rank}\n🍪 <b>Баланс:</b> {u['cookies']} 🍪")
    await message.answer_photo(photo=PHOTO_URL, caption=txt, reply_markup=await main_kb(u['user_id']))

# =========================================================
# ВСЕ ОБРАБОТЧИКИ КНОПОК
# =========================================================
@router.callback_query(F.data == "back_to_main")
async def back(callback: CallbackQuery):
    u, _, rank = await get_data(callback.from_user.id)
    txt = (f"👤 <b>Ник:</b> {u['name']}\n🆔 <b>ID:</b> <code>{u['user_id']}</code>\n"
           f"📊 <b>Рейтинг:</b> #{rank}\n🍪 <b>Баланс:</b> {u['cookies']} 🍪")
    await callback.message.edit_caption(caption=txt, reply_markup=await main_kb(u['user_id']))

@router.callback_query(F.data == "games_menu")
async def games(callback: CallbackQuery):
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="💣 Мины", callback_data="play_mines"), InlineKeyboardButton(text="🎲 Кубик", callback_data="play_dice"))
    kb.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main"))
    await callback.message.edit_caption(caption="🕹 <b>ИГРОВОЙ ЗАЛ</b>", reply_markup=kb.as_markup())

@router.callback_query(F.data == "ref_menu")
async def refs(callback: CallbackQuery, bot: Bot):
    link = await create_start_link(bot, str(callback.from_user.id), encode=False)
    txt = f"👥 <b>РЕФЕРАЛЫ</b>\nБонус: 500 🍪\nТвоя ссылка: <code>{link}</code>"
    await callback.message.edit_caption(caption=txt, reply_markup=InlineKeyboardBuilder().row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")).as_markup())

@router.callback_query(F.data == "quests_menu")
async def quests(callback: CallbackQuery):
    _, q, _ = await get_data(callback.from_user.id)
    txt = f"📜 <b>КВЕСТЫ</b>\nИгры сегодня: {q['daily_game']}/1\nМины (нед): {q['weekly_mines']}/50"
    await callback.message.edit_caption(caption=txt, reply_markup=InlineKeyboardBuilder().row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")).as_markup())

# =========================================================
# ФЕНИКС И ВЫДАЧА
# =========================================================
@router.message(F.text.lower().contains("феникс"))
async def fenix(message: Message):
    u, _, _ = await get_data(message.from_user.id)
    now = datetime.now()
    if u['last_fenix'] and now < datetime.fromisoformat(u['last_fenix']) + timedelta(hours=5):
        return await message.reply("⏳ КД 5 часов!")
    amt = random.randint(300, 1000)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET cookies = cookies + ?, last_fenix = ? WHERE user_id=?", (amt, now.isoformat(), message.from_user.id))
        await db.commit()
    await message.reply(f"🔥 +{amt} 🍪 за слово феникс!")

@router.message(F.text.startswith("/add") & F.from_user.id.in_(config.ADMIN_IDS))
async def admin_add(message: Message):
    try:
        _, uid, amt = message.text.split()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE users SET cookies = cookies + ? WHERE user_id=?", (amt, uid))
            await db.commit()
        await message.answer(f"✅ Выдано {amt}")
    except: pass

async def main():
    await init_db()
    bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__": asyncio.run(main())