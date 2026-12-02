import asyncio
import logging
import random
from datetime import datetime, date
import aiosqlite
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, LabeledPrice, PreCheckoutQuery
)

# ================= SOZLAMALAR =================
TOKEN = "9197329894:AAHeDSXixRBNcCnyYlBsIdfIOj1CYVNlqG4"
ADMIN_ID = 8827238956
DB_NAME = "yumicoin_super.db"
# ==============================================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=TOKEN)
dp = Dispatcher()

# ================= HOLATLAR (FSM) =================
class AdminState(StatesGroup):
    add_srv_name = State()
    add_srv_price = State()
    add_srv_limit = State()
    add_task_type = State()
    add_task_title = State()
    add_task_url = State()
    add_task_reward = State()
    add_wheel_label = State()
    add_wheel_reward = State()
    set_wheel_cost = State()
    add_btn_name = State()
    add_btn_text = State()
    add_shop_title = State()
    add_shop_coins = State()
    add_shop_stars = State()
    add_shop_uzs = State()
    set_pay_info = State()
    set_banner = State()
    set_welcome = State()
    set_tap_limit = State()
    set_tap_reward = State()
    give_coin_id = State()
    give_coin_amount = State()
    broadcast_msg = State()

class UserState(StatesGroup):
    order_link = State()
    task_proof = State()
    buy_proof = State()

# ================= BAZA (SQLite) =================
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            full_name TEXT,
            coins INTEGER DEFAULT 500,
            ref_by INTEGER,
            refs_count INTEGER DEFAULT 0,
            taps_today INTEGER DEFAULT 0,
            last_tap_date TEXT,
            last_daily TEXT
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            price INTEGER,
            daily_limit INTEGER DEFAULT 0
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            service_id INTEGER,
            service_name TEXT,
            link TEXT,
            price INTEGER,
            status TEXT DEFAULT 'pending',
            created_date TEXT
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_type TEXT,
            title TEXT,
            url TEXT,
            reward INTEGER
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS completed_tasks (
            user_id INTEGER,
            task_id INTEGER,
            PRIMARY KEY (user_id, task_id)
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS wheel_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT,
            reward INTEGER
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS custom_buttons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            content TEXT
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS shop_packs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            coins INTEGER,
            stars INTEGER,
            uzs_text TEXT
        )""")

        defaults = {
            "admin_kassa": "0",
            "banner_file_id": "",
            "welcome_text": "👋 <b>Xush kelibsiz!</b>\n\n🎁 Sovg'a bosing, vazifalar bajaring, baraban aylantiring va <b>Obunachi, Prosmotr, Layk</b> buyurtma qiling!",
            "tap_limit": "200",
            "tap_box_reward": "500",
            "wheel_cost": "300",
            "ref_bonus": "1000",
            "daily_bonus": "500",
            "pay_info": "💳 To'lov uchun @CryptoBot yoki Admin bilan bog'laning."
        }
        for k, v in defaults.items():
            await db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

        cur = await db.execute("SELECT COUNT(*) FROM services")
        if (await cur.fetchone())[0] == 0:
            await db.execute("INSERT INTO services (name, price, daily_limit) VALUES (?, ?, ?)", ("🎁 Tekin 100 ta Layk (Aksiya)", 0, 0))
            await db.execute("INSERT INTO services (name, price, daily_limit) VALUES (?, ?, ?)", ("👤 100 ta Obunachi", 7000, 10))
            await db.execute("INSERT INTO services (name, price, daily_limit) VALUES (?, ?, ?)", ("👁 1000 ta Prosmotr", 1500, 0))
            await db.execute("INSERT INTO services (name, price, daily_limit) VALUES (?, ?, ?)", ("❤️ 100 ta Reaksiya/Layk", 1000, 0))

        cur = await db.execute("SELECT COUNT(*) FROM wheel_items")
        if (await cur.fetchone())[0] == 0:
            for lbl, rew in [("100 Coin", 100), ("500 Coin", 500), ("2000 Coin", 2000), ("5000 Coin 🎉", 5000), ("Bo'sh 😅", 0)]:
                await db.execute("INSERT INTO wheel_items (label, reward) VALUES (?, ?)", (lbl, rew))

        cur = await db.execute("SELECT COUNT(*) FROM shop_packs")
        if (await cur.fetchone())[0] == 0:
            await db.execute("INSERT INTO shop_packs (title, coins, stars, uzs_text) VALUES (?, ?, ?, ?)", ("50 000 Coin Paketi", 50000, 50, "15 000 so'm / 1.5 USDT"))

        await db.commit()

async def get_setting(key: str) -> str:
    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = await cur.fetchone()
        return row[0] if row else ""

async def set_setting(key: str, value: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
        await db.commit()

async def get_user(user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        return await cur.fetchone()

async def add_coins(user_id: int, amount: int):
    if user_id == ADMIN_ID:
        return
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE users SET coins = coins + ? WHERE user_id=?", (amount, user_id))
        await db.commit()

async def add_kassa(amount: int):
    if amount <= 0:
        return
    cur_val = int(await get_setting("admin_kassa") or 0)
    await set_setting("admin_kassa", str(cur_val + amount))

# ================= MENYULAR =================
async def main_menu(user_id: int):
    kb = [
        [KeyboardButton(text="🎁 Sovg'a bosish"), KeyboardButton(text="🎡 Omad barabani")],
        [KeyboardButton(text="🚀 Buyurtma berish"), KeyboardButton(text="💰 Coin yig'ish")],
        [KeyboardButton(text="💎 Coin sotib olish"), KeyboardButton(text="👤 Kabinetim")]
    ]
    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute("SELECT name FROM custom_buttons")
        rows = await cur.fetchall()
        row_buf = []
        for (name,) in rows:
            row_buf.append(KeyboardButton(text=name))
            if len(row_buf) == 2:
                kb.append(row_buf)
                row_buf = []
        if row_buf:
            kb.append(row_buf)
    if user_id == ADMIN_ID:
        kb.append([KeyboardButton(text="👑 SUPER ADMIN PANEL")])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

# ================= START =================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    user = await get_user(uid)
    if not user:
        ref_id = None
        args = message.text.split()
        if len(args) > 1 and args[1].isdigit() and int(args[1]) != uid:
            ref_id = int(args[1])
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("INSERT INTO users (user_id, full_name, coins, ref_by) VALUES (?, ?, ?, ?)",
                             (uid, message.from_user.full_name, 500, ref_id))
            if ref_id:
                bonus = int(await get_setting("ref_bonus") or 1000)
                await db.execute("UPDATE users SET coins = coins + ?, refs_count = refs_count + 1 WHERE user_id=?", (bonus, ref_id))
                try:
                    await bot.send_message(ref_id, f"🎉 Yangi do'st taklif qildingiz! +{bonus} coin qo'shildi.")
                except:
                    pass
            await db.commit()

    welcome = await get_setting("welcome_text")
    banner = await get_setting("banner_file_id")
    menu = await main_menu(uid)
    if banner:
        try:
            await message.answer_photo(photo=banner, caption=welcome, parse_mode="HTML", reply_markup=menu)
            return
        except:
            pass
    await message.answer(welcome, parse_mode="HTML", reply_markup=menu)

# ================= 1. SOVG'A BOSISH (TAPPER 200) =================
@dp.message(F.text == "🎁 Sovg'a bosish")
async def tap_menu(message: Message):
    uid = message.from_user.id
    today = str(date.today())
    async with aiosqlite.connect(DB_NAME) as db:
        cur = await db.execute("SELECT taps_today, last_tap_date FROM users WHERE user_id=?", (uid,))
        taps, ldate = await cur.fetchone()
        if ldate != today:
            taps = 0
            await db.execute("UPDATE users SET taps_today=0, last_tap_date=? WHERE user_id=?", (today, uid))
            await db.commit()
    limit = int(await get_setting("tap_limit") or 200)
  
