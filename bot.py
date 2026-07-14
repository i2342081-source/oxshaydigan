import logging
import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.webhook.aiohttp_impl import SimpleRequestHandler
from aiohttp import web

# =====================================================================
# 1. SOZLAMALAR
# =====================================================================
API_TOKEN = '8909306086:AAF0SmEd7CANXhZrNs2gnB5LY0Z_rDywt54'  # Botfather'dan olingan token
GROUP_CHAT_ID = -5511607546   # Guruh ID-si

# Webhook uchun kerakli ma'lumotlar:
WEBHOOK_HOST = 'https://sizning_domeningiz.uz'  # IP yoki Domen (https bo'lishi shart!)
WEBHOOK_PATH = f'/webhook/{API_TOKEN}'
WEBHOOK_URL = f"{WEBHOOK_HOST}{WEBHOOK_PATH}"

# Mahalliy server sozlamalari
WEB_SERVER_HOST = "0.0.0.0"  # Hamma IP'lardan ulanishni qabul qiladi
WEB_SERVER_PORT = 8080       # Port (serveringizda ochiq bo'lgan portni yozing)

# Loglarni sozlash
logging.basicConfig(level=logging.INFO)

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

# =====================================================================
# 2. MIJOZ TUGMALARI VA LOKATSIYANI QABUL QILISH
# =====================================================================

@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    kb = ReplyKeyboardBuilder()
    kb.button(text="📍 Lokatsiyani yuborish", request_location=True)
    kb.adjust(1)
    
    await message.answer(
        "👋 Assalomu alaykum! Buyurtma berish uchun pastdagi tugmani bosib lokatsiyangizni yuboring.",
        reply_markup=kb.as_markup(resize_keyboard=True, one_time_keyboard=True)
    )

@dp.message(F.location)
async def handle_location_order(message: types.Message):
    user_id = message.from_user.id
    user_name = message.from_user.full_name
    username = f"@{message.from_user.username}" if message.from_user.username else "Mavjud emas"
    
    lat = message.location.latitude
    lon = message.location.longitude

    group_msg_text = (
        f"🔔 **Yangi buyurtma keldi!**\n\n"
        f"👤 **Mijoz:** {user_name} ({username})\n"
        f"🆔 **ID:** `{user_id}`\n"
        f"📍 **Lokatsiya:** Quyida yuborildi 👇"
    )

    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="✅ Qabul qilish", callback_data=f"accept_{user_id}")
    keyboard.button(text="❌ Rad etish", callback_data=f"reject_{user_id}")
    keyboard.adjust(2)

    main_message = await bot.send_message(
        chat_id=GROUP_CHAT_ID,
        text=group_msg_text,
        reply_markup=keyboard.as_markup(),
        parse_mode="Markdown"
    )

    await bot.send_location(
        chat_id=GROUP_CHAT_ID,
        latitude=lat,
        longitude=lon,
        reply_to_message_id=main_message.message_id
    )

    await message.answer(
        "✅ Rahmat! Buyurtmangiz va lokatsiyangiz guruhga yuborildi. Operatorlarimiz tez orada bog'lanishadi.",
        reply_markup=types.ReplyKeyboardRemove()
    )


# =====================================================================
# 3. GURUHDA OPERATOR TUGMANI BOSGANDA ISHLAYDIGAN QISM
# =====================================================================

@dp.callback_query(F.data.startswith("accept_"))
async def accept_order(callback: types.CallbackQuery):
    user_id = int(callback.data.split("_")[1])
    operator_name = callback.from_user.full_name

    try:
        await bot.send_message(
            chat_id=user_id,
            text="🔄 **Buyurtmangiz qayta ishlanmoqda, tez orada yoningizda bo'ladi!**"
        )
        
        new_text = f"{callback.message.text}\n\n🟢 **Qabul qildi:** {operator_name}"
        await callback.message.edit_text(text=new_text, reply_markup=None)
        
        await callback.answer("Mijozga 'qayta ishlanmoqda' xabari yuborildi!", show_alert=True)
        
    except Exception as e:
        await callback.answer("❌ Xatolik: Mijoz botni bloklagan bo'lishi mumkin.", show_alert=True)


@dp.callback_query(F.data.startswith("reject_"))
async def reject_order(callback: types.CallbackQuery):
    user_id = int(callback.data.split("_")[1])
    operator_name = callback.from_user.full_name

    try:
        await bot.send_message(
            chat_id=user_id,
            text="❌ Afsuski, buyurtmangiz ma'lum sabablarga ko'ra **rad etildi**."
        )
        
        new_text = f"{callback.message.text}\n\n🔴 **Rad etdi:** {operator_name}"
        await callback.message.edit_text(text=new_text, reply_markup=None)
        
        await callback.answer("Buyurtma rad etildi.", show_alert=True)
        
    except Exception as e:
        await callback.answer("❌ Xatolik: Mijoz botni bloklagan bo'lishi mumkin.", show_alert=True)


# =====================================================================
# 4. WEBHOOK HODISALARI VA BOTNI ISHGA TUSHIRISH
# =====================================================================

async def on_startup(bot: Bot) -> None:
    # Bot ishga tushganda Telegram serverlariga Webhook manzilimizni o'rnatamiz
    await bot.set_webhook(url=WEBHOOK_URL)
    logging.info(f"Webhook o'rnatildi: {WEBHOOK_URL}")

async def on_shutdown(bot: Bot) -> None:
    # Bot o'chganda webhook aloqasini o'chiramiz (ixtiyoriy)
    await bot.delete_webhook()
    logging.info("Webhook o'chirildi.")

def main():
    # Webhook hodisalarini DP ga bog'laymiz
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    # Veb server yaratamiz
    app = web.Application()

    # So'rovlarni qayta ishlovchi dispatcher
    webhook_requests_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot
    )
    
    # Kelayotgan webhook yo'lini veb-serverga ulaymiz
    webhook_requests_handler.register(app, path=WEBHOOK_PATH)

    # Serverni ishga tushiramiz
    web.run_app(
        app,
        host=WEB_SERVER_HOST,
        port=WEB_SERVER_PORT
    )

if __name__ == '__main__':
    main()