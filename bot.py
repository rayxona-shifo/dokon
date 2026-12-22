"""Savdo uchun Telegram bot + Mini App (aiogram 3)."""
import asyncio
import hashlib
import html
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import (BotCommand, KeyboardButton, MenuButtonWebApp, Message, ReplyKeyboardMarkup,
                           WebAppInfo)
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL")          # HTTPS manzil, masalan https://username.github.io/shop/
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))    # buyurtmalar keladigan chat (sizning Telegram ID)

if WEBAPP_URL:
    # Har yangi versiyada manzil o'zgaradi, shunda Telegram do'konning eski nusxasini ochmaydi.
    WEBAPP_URL += ("&" if "?" in WEBAPP_URL else "?") + "v=" + (os.getenv("RENDER_GIT_COMMIT", "")[:7] or "dev")

BASE = Path(__file__).parent
# Narxlar botda ham shu fayldan olinadi: mijoz narxni o'zgartirib yubora olmaydi.
PRODUCTS = {p["id"]: p for p in json.loads((BASE / "webapp" / "products.json").read_text("utf-8"))}
# Ruscha tarjimalar: do'kon ham, bot ham shu fayldan oladi.
RU = json.loads((BASE / "webapp" / "products.ru.json").read_text("utf-8"))
ORDERS_FILE = BASE / "orders.jsonl"
TASHKENT = timezone(timedelta(hours=5))
WEBHOOK_PATH = "/telegram"

dp = Dispatcher()


TEXT = {
    "uz": {
        "currency": "so'm", "no_price": "narxi kelishiladi", "total": "Jami",
        "plus_no_price": " + narxi kelishiladigan mahsulotlar", "open": "🛒 Do'konni ochish",
        "accepted": "✅ <b>Buyurtma #{id} qabul qilindi!</b>\n\n{body}\n\nTez orada operator siz bilan bog'lanadi.",
        "bad_data": "❌ Buyurtma ma'lumotini o'qib bo'lmadi. Qaytadan urinib ko'ring.",
        "empty": "❌ Savat bo'sh yoki noto'g'ri.",
    },
    "ru": {
        "currency": "сум", "no_price": "цена договорная", "total": "Итого",
        "plus_no_price": " + товары с договорной ценой", "open": "🛒 Открыть магазин",
        "accepted": "✅ <b>Заказ #{id} принят!</b>\n\n{body}\n\nОператор скоро свяжется с вами.",
        "bad_data": "❌ Не удалось прочитать заказ. Попробуйте ещё раз.",
        "empty": "❌ Корзина пуста или заказ неверный.",
    },
}


def order_lang(data: dict) -> str:
    return "ru" if data.get("lang") == "ru" else "uz"


def fmt(n: int, lang: str = "uz") -> str:
    return f"{n:,}".replace(",", " ") + " " + TEXT[lang]["currency"]


def shop_keyboard(lang: str = "uz") -> ReplyKeyboardMarkup:
    # sendData faqat oddiy (reply) klaviatura tugmasidan ochilgan mini appda ishlaydi.
    url = WEBAPP_URL + ("&lang=ru" if lang == "ru" else "")
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=TEXT[lang]["open"], web_app=WebAppInfo(url=url))]],
        resize_keyboard=True,
    )


def order_body(items: list[dict], total: int, customer: dict, lang: str) -> str:
    """Buyurtma matni: guruhga doim o'zbekcha, mijozga o'zi tanlagan tilda."""
    tx = TEXT[lang]

    def term(s: str) -> str:
        return RU["terms"].get(s, s) if lang == "ru" else s

    lines = []
    for i in items:
        name = i["name"]
        if lang == "ru":
            name = RU["products"].get(str(i["id"]), {}).get("name", name)
        price = tx["no_price"] if i["price"] is None else fmt(i["price"] * i["qty"], lang)
        lines.append(f"{PRODUCTS[i['id']]['emoji']} {html.escape(name)} ({html.escape(term(i['variant']))}) "
                     f"× {i['qty']} = {price}")
    plus = tx["plus_no_price"] if any(i["price"] is None for i in items) else ""
    e = {k: html.escape(v) for k, v in customer.items()}
    return (
        "\n".join(lines)
        + f"\n\n<b>{tx['total']}: {fmt(total, lang)}{plus}</b>\n"
        + f"👤 {e['name']}\n📞 {e['phone']}\n📍 {e['address']}\n💳 {html.escape(term(customer['payment']))}"
        + (f"\n💬 {e['comment']}" if e["comment"] else "")
    )


def now_tashkent() -> datetime:
    return datetime.now(TASHKENT)


def new_order_id(now: datetime) -> str:
    # Vaqtga asoslangan raqam: server qayta ishga tushsa ham takrorlanmaydi (masalan 2112-143005).
    return now.strftime("%d%m-%H%M%S")


def is_admin(message: Message) -> bool:
    return bool(ADMIN_ID) and ADMIN_ID in (message.from_user.id, message.chat.id)


@dp.message(CommandStart())
async def start(message: Message):
    logging.info("/start: user=%s chat=%s", message.from_user.id, message.chat.id)
    await message.answer(
        f"Assalomu alaykum, {html.escape(message.from_user.first_name)}! 👋\n\n"
        "🌿 <b>Rayxona shifo</b> do'koniga xush kelibsiz: tabiiy choy-yig'malar, ma'junlar va malhamlar.\n\n"
        "Pastdagi <b>🛒 Do'konni ochish</b> tugmasini bosing, mahsulotlarni tanlang va buyurtma bering.\n\n"
        "📩 Savollar uchun: @xasanv77, @Abdulbosit11111\n\n"
        "🇷🇺 Магазин работает и на русском: откройте его и нажмите <b>Русский</b> вверху.",
        reply_markup=shop_keyboard(),
    )


# "/шв" — kirill klaviaturada terilgan "/id"
@dp.message(Command("id", "шв", "ид"))
async def my_id(message: Message):
    text = f"Sizning Telegram ID: <code>{message.from_user.id}</code>"
    if message.chat.type != "private":
        text += f"\nShu guruh ID: <code>{message.chat.id}</code>"
    await message.answer(text)


@dp.message(F.web_app_data)
async def on_order(message: Message, bot: Bot):
    """Zaxira yo'l: do'kon pastdagi klaviatura tugmasidan ochilib, sendData bilan yuborilganda."""
    try:
        data = json.loads(message.web_app_data.data)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        await message.answer(TEXT["uz"]["bad_data"] + "\n" + TEXT["ru"]["bad_data"])
        return
    u = message.from_user
    logging.info("Buyurtma Telegram orqali (sendData) keldi: user=%s", u.id)
    if not await process_order(bot, data, u.id, u.username, u.full_name):
        lang = order_lang(data)
        await message.answer(TEXT[lang]["empty"], reply_markup=shop_keyboard(lang))


async def process_order(bot: Bot, data: dict, user_id: int, username: str | None, full_name: str) -> str | None:
    """Buyurtmani tekshiradi, saqlaydi, mijozga va adminlarga yuboradi. Buyurtma raqamini qaytaradi."""
    lang, total, items = order_lang(data), 0, []
    for item in data.get("items") or []:
        if not isinstance(item, dict):
            continue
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
        total += (price or 0) * qty
        items.append({"id": product["id"], "name": product["name"], "variant": variant["name"],
                      "qty": qty, "price": price})

    if not items:
        return None

    now = now_tashkent()
    order_id = new_order_id(now)
    customer = {k: str(data.get(k, ""))[:300] for k in ("name", "phone", "address", "comment", "payment")}
    record = {
        "order_id": order_id,
        "date": now.isoformat(timespec="seconds"),
        "user_id": user_id,
        "username": username,
        "items": items,
        "total": total,
        "lang": lang,
        **customer,
    }
    with ORDERS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    if ADMIN_ID:
        who = f"@{username}" if username else f'<a href="tg://user?id={user_id}">{html.escape(full_name)}</a>'
        body = order_body(items, total, customer, "uz")
        note = "\n\n🗣 Mijoz do'konni rus tilida ishlatdi" if lang == "ru" else ""
        try:
            await bot.send_message(ADMIN_ID, f"🆕 <b>Yangi buyurtma #{order_id}</b> — {who}\n\n{body}{note}")
        except Exception:
            logging.exception("Buyurtmani admin chatiga (%s) yuborib bo'lmadi", ADMIN_ID)

    try:
        await bot.send_message(
            user_id,
            TEXT[lang]["accepted"].format(id=order_id, body=order_body(items, total, customer, lang)),
            reply_markup=shop_keyboard(lang),
        )
    except Exception:
        logging.exception("Mijozga (%s) tasdiq yuborib bo'lmadi", user_id)
    return order_id


@dp.message(Command("orders"))
async def last_orders(message: Message):
    if not is_admin(message):
        return
    if not ORDERS_FILE.exists():
        await message.answer("Server oxirgi marta ishga tushgandan beri buyurtma yo'q. "
                             "Barcha buyurtmalar shu chatga xabar bo'lib kelgan.")
        return
    rows = ORDERS_FILE.read_text("utf-8").strip().splitlines()[-10:]
    text = "\n".join(
        f"#{o['order_id']} · {o['date'][:16].replace('T', ' ')} · {html.escape(o['name'])} · {fmt(o['total'])}"
        for o in map(json.loads, rows)
    )
    await message.answer(f"<b>Oxirgi buyurtmalar:</b>\n{text}")


@dp.message()
async def other_message(message: Message):
    # Boshqa xabarlar: javob bermaymiz, faqat logga turini yozamiz.
    logging.info("Boshqa xabar: tur=%s chat=%s", message.content_type, message.chat.type)


async def health(request: web.Request) -> web.Response:
    return web.Response(text="Rayxona shifo bot ishlayapti")


CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type"}


async def order_options(request: web.Request) -> web.Response:
    return web.Response(headers=CORS)


async def ping(request: web.Request) -> web.Response:
    """Do'kon ochilganda va tugma bosilganda yuboradigan belgi: qayerda to'xtab qolishini loglardan ko'rish uchun.
    Shu bilan birga uxlab qolgan bepul serverni oldindan uyg'otadi."""
    q = {k: v[:40] for k, v in request.query.items()}
    logging.info("Do'kon belgisi: %s", q)
    return web.Response(text="ok", headers=CORS)


async def order_http(request: web.Request) -> web.Response:
    """Mini app buyurtmani shu yerga yuboradi: do'kon qaysi tugmadan ochilganidan qat'i nazar ishlaydi.
    Telegram imzosi (initData) tekshiriladi, shuning uchun soxta buyurtma yuborib bo'lmaydi."""
    def reply(status: int, **payload) -> web.Response:
        return web.json_response(payload, status=status, headers=CORS)

    try:
        payload = json.loads(await request.text())
        init = safe_parse_webapp_init_data(BOT_TOKEN, payload["initData"])
        order = payload["order"]
    except (ValueError, KeyError, TypeError):
        return reply(403, ok=False, error="Telegram ma'lumoti tasdiqlanmadi")
    if not init.user or not isinstance(order, dict):
        return reply(400, ok=False, error="Noto'g'ri so'rov")
    if datetime.now(timezone.utc).timestamp() - init.auth_date.timestamp() > 86400:
        return reply(403, ok=False, error="Do'konni qaytadan oching")

    u = init.user
    full_name = " ".join(filter(None, [u.first_name, u.last_name]))
    order_id = await process_order(request.app["bot"], order, u.id, u.username, full_name)
    if not order_id:
        return reply(400, ok=False, error="Savat bo'sh yoki noto'g'ri")
    return reply(200, ok=True, order_id=order_id)


async def run_webhook(bot: Bot, base_url: str):
    """Serverda (Render) ishlash: Telegram xabarlarni shu manzilga yuboradi va uxlab qolgan serverni uyg'otadi."""
    secret = hashlib.sha256(BOT_TOKEN.encode()).hexdigest()[:32]
    app = web.Application()
    app["bot"] = bot
    app.router.add_get("/", health)
    app.router.add_post("/order", order_http)
    app.router.add_get("/ping", ping)
    app.router.add_route("OPTIONS", "/order", order_options)
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=secret).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    await bot.set_webhook(base_url.rstrip("/") + WEBHOOK_PATH, secret_token=secret,
                          allowed_updates=dp.resolve_used_update_types())
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000"))).start()
    logging.info("Webhook rejimi: %s%s", base_url, WEBHOOK_PATH)
    await asyncio.Event().wait()


async def main():
    if not BOT_TOKEN or not WEBAPP_URL:
        raise SystemExit("BOT_TOKEN va WEBAPP_URL sozlanmagan (.env yoki server sozlamalari)")
    logging.basicConfig(level=logging.INFO)
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    # "/" tugmasini bosganda chiqadigan buyruqlar menyusi
    await bot.set_my_commands([
        BotCommand(command="start", description="Do'konni ochish"),
        BotCommand(command="id", description="Telegram ID va guruh ID ni bilish"),
        BotCommand(command="orders", description="Oxirgi buyurtmalar (admin)"),
    ])
    await bot.set_my_commands([
        BotCommand(command="start", description="Открыть магазин"),
        BotCommand(command="id", description="Узнать Telegram ID и ID группы"),
        BotCommand(command="orders", description="Последние заказы (админ)"),
    ], language_code="ru")
    # Yozish joyi yonidagi "Do'kon" tugmasi ham doim yangi versiyani ochadi.
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text="🛒 Do'kon", web_app=WebAppInfo(url=WEBAPP_URL)))
    # Render o'zi RENDER_EXTERNAL_URL ni beradi; boshqa serverda WEBHOOK_BASE_URL ni qo'lda yozish mumkin.
    base_url = os.getenv("RENDER_EXTERNAL_URL") or os.getenv("WEBHOOK_BASE_URL")
    if base_url:
        await run_webhook(bot, base_url)
    else:
        await bot.delete_webhook()  # kompyuterda oddiy (polling) rejimda ishlash
        await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
