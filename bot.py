"""Savdo uchun Telegram bot + Mini App (aiogram 3)."""
import asyncio
import html
import json
import logging
import os
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, WebAppInfo
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL")          # HTTPS manzil, masalan https://username.github.io/shop/
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))    # buyurtmalar keladigan chat (sizning Telegram ID)

BASE = Path(__file__).parent
# Narxlar botda ham shu fayldan olinadi: mijoz narxni o'zgartirib yubora olmaydi.
PRODUCTS = {p["id"]: p for p in json.loads((BASE / "webapp" / "products.json").read_text("utf-8"))}
ORDERS_FILE = BASE / "orders.jsonl"

dp = Dispatcher()


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " so'm"


def shop_keyboard() -> ReplyKeyboardMarkup:
    # sendData faqat oddiy (reply) klaviatura tugmasidan ochilgan mini appda ishlaydi.
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🛒 Do'konni ochish", web_app=WebAppInfo(url=WEBAPP_URL))]],
        resize_keyboard=True,
    )


def next_order_id() -> int:
    if not ORDERS_FILE.exists():
        return 1
    with ORDERS_FILE.open(encoding="utf-8") as f:
        return sum(1 for _ in f) + 1


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        f"Assalomu alaykum, {html.escape(message.from_user.first_name)}! 👋\n\n"
        "🌿 <b>Rayxona shifo</b> do'koniga xush kelibsiz: tabiiy choy-yig'malar, ma'junlar va malhamlar.\n\n"
        "Pastdagi <b>🛒 Do'konni ochish</b> tugmasini bosing, mahsulotlarni tanlang va buyurtma bering.\n\n"
        "📩 Savollar uchun: @xasanv77, @Abdulbosit11111",
        reply_markup=shop_keyboard(),
    )


@dp.message(Command("id"))
async def my_id(message: Message):
    text = f"Sizning Telegram ID: <code>{message.from_user.id}</code>"
    if message.chat.type != "private":
        text += f"\nShu guruh ID: <code>{message.chat.id}</code>"
    await message.answer(text)


@dp.message(F.web_app_data)
async def on_order(message: Message, bot: Bot):
    try:
        data = json.loads(message.web_app_data.data)
    except json.JSONDecodeError:
        await message.answer("❌ Buyurtma ma'lumotini o'qib bo'lmadi. Qaytadan urinib ko'ring.")
        return

    lines, total, items, has_no_price = [], 0, [], False
    for item in data.get("items", []):
        product = PRODUCTS.get(item.get("id"))
        try:
            qty = int(item.get("qty", 0))
            vi = int(item.get("v", 0))
        except (TypeError, ValueError):
            continue
        if not product or not 0 < qty <= 99 or not 0 <= vi < len(product["variants"]):
            continue
        variant = product["variants"][vi]
        price = variant.get("price")  # None = narxi kelishiladi
        if price is None:
            has_no_price = True
            sum_text = "narxi kelishiladi"
        else:
            total += price * qty
            sum_text = fmt(price * qty)
        items.append({"id": product["id"], "name": product["name"], "variant": variant["name"],
                      "qty": qty, "price": price})
        lines.append(f"{product['emoji']} {html.escape(product['name'])} ({html.escape(variant['name'])}) "
                     f"× {qty} = {sum_text}")

    if not items:
        await message.answer("❌ Savat bo'sh yoki noto'g'ri.", reply_markup=shop_keyboard())
        return

    order_id = next_order_id()
    customer = {k: str(data.get(k, ""))[:300] for k in ("name", "phone", "address", "comment", "payment")}
    record = {
        "order_id": order_id,
        "date": datetime.now().isoformat(timespec="seconds"),
        "user_id": message.from_user.id,
        "username": message.from_user.username,
        "items": items,
        "total": total,
        **customer,
    }
    with ORDERS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    e = {k: html.escape(v) for k, v in customer.items()}
    body = (
        "\n".join(lines)
        + f"\n\n<b>Jami: {fmt(total)}{' + narxi kelishiladigan mahsulotlar' if has_no_price else ''}</b>\n"
        f"👤 {e['name']}\n📞 {e['phone']}\n📍 {e['address']}\n💳 {e['payment']}"
        + (f"\n💬 {e['comment']}" if e["comment"] else "")
    )

    await message.answer(
        f"✅ <b>Buyurtma #{order_id} qabul qilindi!</b>\n\n{body}\n\nTez orada operator siz bilan bog'lanadi.",
        reply_markup=shop_keyboard(),
    )

    if ADMIN_ID:
        u = message.from_user
        who = f"@{u.username}" if u.username else f'<a href="tg://user?id={u.id}">{html.escape(u.full_name)}</a>'
        await bot.send_message(ADMIN_ID, f"🆕 <b>Yangi buyurtma #{order_id}</b> — {who}\n\n{body}")


@dp.message(Command("orders"))
async def last_orders(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    if not ORDERS_FILE.exists():
        await message.answer("Hali buyurtma yo'q.")
        return
    rows = ORDERS_FILE.read_text("utf-8").strip().splitlines()[-10:]
    text = "\n".join(
        f"#{o['order_id']} · {o['date'][:16].replace('T', ' ')} · {html.escape(o['name'])} · {fmt(o['total'])}"
        for o in map(json.loads, rows)
    )
    await message.answer(f"<b>Oxirgi buyurtmalar:</b>\n{text}")


async def main():
    if not BOT_TOKEN or not WEBAPP_URL:
        raise SystemExit(".env faylida BOT_TOKEN va WEBAPP_URL ni yozing")
    logging.basicConfig(level=logging.INFO)
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
