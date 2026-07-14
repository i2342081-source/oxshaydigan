import telebot
from telebot.types import WebAppInfo, ReplyKeyboardMarkup, KeyboardButton
from flask import Flask, render_template_string, request, jsonify
import threading
import json
import os

# MA'LUMOTLAR
BOT_TOKEN = "8909306086:AAF0SmEd7CANXhZrNs2gnB5LY0Z_rDywt54"
GURUH_CHAT_ID = "5511607546"

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# Ushbu funksiya dinamik ravishda server manzilini aniqlaydi
def get_webapp_url():
    # Agar Render serverida bo'lsak, u o'z linkini avtomat beradi, aks holda local
    render_url = os.environ.get("RENDER_EXTERNAL_URL")
    return render_url if render_url else "http://127.0.0.1:5000"

db = {
    "salat_sezar": {"nomi": "Sezar salati", "narxi": 35000},
    "salat_yunoncha": {"nomi": "Yunoncha salat", "narxi": 30000},
    "salat_bahor": {"nomi": "Bahor salati", "narxi": 20000}
}

@bot.message_handler(commands=['start'])
def send_welcome(message):
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    # Avtomat ravishda serverdagi link olinadi!
    markup.add(KeyboardButton("🥗 Menyuni ochish", web_app=WebAppInfo(url=get_webapp_url())))
    bot.send_message(message.chat.id, "🥗 Anaxon Salatlari botiga xush kelibsiz! Buyurtma berish uchun pastdagi tugmani bosing:", reply_markup=markup)

@bot.message_handler(content_types=['web_app_data'])
def handle_web_app_data(message):
    try:
        data = json.loads(message.web_app_data.data)
        items = "\n".join(data['items'])
        buyurtma = f"🛒 **YANGI BUYURTMA!**\n\n👤 **Mijoz:** {message.from_user.first_name}\n📋 **Buyurtma:**\n{items}\n\n💰 **Jami:** {data['total_price']:,} so'm"
        bot.send_message(GURUH_CHAT_ID, buyurtma, parse_mode="Markdown")
        bot.send_message(message.chat.id, "✅ Rahmat! Buyurtmangiz qabul qilindi.")
    except Exception as e:
        bot.send_message(message.chat.id, f"Xato: {str(e)}")

@app.route('/')
def menu_page():
    html_menu = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <script src="https://telegram.org/js/telegram-web-app.js"></script>
        <style>
            body { font-family: sans-serif; background: #f8f9fa; padding: 15px; margin: 0; }
            h2 { text-align: center; color: #2c3e50; }
            .item { background: white; padding: 15px; margin-bottom: 10px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); display: flex; justify-content: space-between; align-items: center; }
            .btn { background: #27ae60; color: white; border: none; padding: 8px 15px; border-radius: 5px; font-weight: bold; }
            .btn-order { position: fixed; bottom: 20px; left: 5%; width: 90%; background: #2980b9; color: white; border: none; padding: 15px; border-radius: 8px; font-size: 16px; font-weight: bold; display: none; }
        </style>
    </head>
    <body>
        <h2>🥗 Anaxon Salatlari</h2>
        <div id="items-list"></div>
        <button id="order-btn" class="btn-order" onclick="sendOrder()">Tasdiqlash (<span id="total-price">0</span> so'm)</button>
        <script>
            const tg = window.Telegram.WebApp; tg.expand();
            const menu = {{ menu_data | tojson }}; const cart = {};
            const listDiv = document.getElementById('items-list');
            for (let key in menu) {
                const item = menu[key];
                const div = document.createElement('div');
                div.className = 'item';
                div.innerHTML = `<div><strong>${item.nomi}</strong><br><span style="color:#7f8c8d">${item.narxi.toLocaleString()} so'm</span></div><button class="btn" onclick="addToCart('${key}')" id="btn-${key}">Qo'shish</button>`;
                listDiv.appendChild(div);
            }
            function addToCart(key) {
                cart[key] = (cart[key] || 0) + 1;
                document.getElementById(`btn-${key}`).innerText = `Qo'shildi (${cart[key]})`;
                updateCart();
            }
            function updateCart() {
                let total = 0; let hasItems = false;
                for (let key in cart) { total += cart[key] * menu[key].narxi; hasItems = true; }
                document.getElementById('total-price').innerText = total.toLocaleString();
                document.getElementById('order-btn').style.display = hasItems ? 'block' : 'none';
            }
            function sendOrder() {
                let items = []; let total = 0;
                for (let key in cart) {
                    let subTotal = cart[key] * menu[key].narxi;
                    items.push(`${menu[key].nomi} x ${cart[key]} (${subTotal.toLocaleString()} so'm)`);
                    total += subTotal;
                }
                tg.sendData(JSON.stringify({ items: items, total_price: total }));
                tg.close();
            }
        </script>
    </body>
    </html>
    """
    return render_template_string(html_menu, menu_data=db)

def run_bot():
    bot.infinity_polling()

# Botni alohida oqimda boshlaymiz
threading.Thread(target=run_bot, daemon=True).start()

if __name__ == '__main__':
    # Server uchun standart portni olamiz
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)