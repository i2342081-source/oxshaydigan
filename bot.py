import logging
import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

# =====================================================================
# 1. SOZLAMALAR
# =====================================================================
import os
from dotenv import load_dotenv

load_dotenv()

API_TOKEN = os.getenv("BOT_TOKEN")
GROUP_CHAT_ID = int(os.getenv("GROUP_CHAT_ID"))

# Loglarni sozlash (Bot qanday ishlayotganini terminalda ko'rish uchun)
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
        "👋 Assalomu alaykum! Anaxon Salatlari botiga xush kelibsiz.\n\n"
        "Buyurtma berish uchun pastdagi tugmani bosib lokatsiyangizni yuboring.",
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
        f"🔔 <b>Yangi buyurtma keldi!</b>\n\n"
        f"👤 <b>Mijoz:</b> {user_name} ({username})\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"📍 <b>Lokatsiya:</b> Quyida yuborildi 👇"
    )

    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="✅ Qabul qilish", callback_data=f"accept_{user_id}")
    keyboard.button(text="❌ Rad etish", callback_data=f"reject_{user_id}")
    keyboard.adjust(2)

    # Guruhga xabarni yuboramiz
    main_message = await bot.send_message(
        chat_id=GROUP_CHAT_ID,
        text=group_msg_text,
        reply_markup=keyboard.as_markup(),
        parse_mode="HTML"
    )

    # Guruhga lokatsiyani yuboramiz (xabarga javob tariqasida)
    await bot.send_location(
        chat_id=GROUP_CHAT_ID,
        latitude=lat,
        longitude=lon,
        reply_to_message_id=main_message.message_id
    )

    await message.answer(
        "✅ Rahmat! Sizning lokatsiyangiz operatorlarimizga muvaffaqiyatli yuborildi. "
        "Tez orada siz bilan bog'lanishadi.",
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
        # Mijozga bot nomidan xabar yuborish
        await bot.send_message(
            chat_id=user_id,
            text="🔄 <b>Buyurtmangiz operator tomonidan qabul qilindi va tayyorlanmoqda!</b>",
            parse_mode="HTML"
        )
        
        # Guruhdagi xabarni yangilash (Tugmalarni olib tashlaymiz)
        new_text = f"{callback.message.text}\n\n🟢 <b>Qabul qildi:</b> {operator_name}"
        await callback.message.edit_text(text=new_text, reply_markup=None, parse_mode="HTML")
        
        await callback.answer("Mijozga qabul qilingani haqida xabar yuborildi!", show_alert=True)
        
    except Exception as e:
        await callback.answer("❌ Xatolik: Mijoz botni to'xtatgan yoki bloklagan bo'lishi mumkin.", show_alert=True)


@dp.callback_query(F.data.startswith("reject_"))
async def reject_order(callback: types.CallbackQuery):
    user_id = int(callback.data.split("_")[1])
    operator_name = callback.from_user.full_name

    try:
        # Mijozga rad etilgani haqida xabar yuborish
        await bot.send_message(
            chat_id=user_id,
            text="❌ Afsuski, buyurtmangiz operator tomonidan <b>rad etildi</b>.",
            parse_mode="HTML"
        )
        
        # Guruhdagi xabarni yangilash (Tugmalarni olib tashlaymiz)
        new_text = f"{callback.message.text}\n\n🔴 <b>Rad etdi:</b> {operator_name}"
        await callback.message.edit_text(text=new_text, reply_markup=None, parse_mode="HTML")
        
        await callback.answer("Buyurtma rad etildi va mijozga xabar berildi.", show_alert=True)
        
    except Exception as e:
        await callback.answer("❌ Xatolik: Mijoz botni to'xtatgan yoki bloklagan bo'lishi mumkin.", show_alert=True)


# =====================================================================
# 4. BOTNI ISHGA TUSHIRISH (POLLING)
# =====================================================================

async def main():
    print("🤖 Bot ishga tushdi...")
    # Botga kelgan eski xabarlarni tozalab, yangidan boshlash
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("🤖 Bot to'xtatildi.")