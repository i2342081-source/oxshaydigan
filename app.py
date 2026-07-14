import os
import sqlite3
import json
import time
import requests
from io import BytesIO
from flask import Flask, render_template_string, request, redirect, url_for, session, send_file
from werkzeug.utils import secure_filename

# Excel yaratish uchun
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

app = Flask(__name__)
app.secret_key = "AnaxonSalatlari_Ultra_Premium_Key_2026"

UPLOAD_FOLDER = os.path.join('static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

DB_NAME = "menu.db"
ADMIN_PASSWORD = "321Parol"
DEFAULT_IMAGE = "https://images.unsplash.com/photo-1540420773420-3366772f4999?w=500"

# LOGOTIP SOZLAMASI
LOGO_PATH = "/static/uploads/logo.png"

# TELEGRAM BOT SOZLAMALARI
BOT_TOKEN = "8909306086:AAF0SmEd7CANXhZrNs2gnB5LY0Z_rDywt54"
# Guruh ID si manfiy bo'lishi kerakligini inobatga olamiz
CHAT_ID = "-5511607546" if not str("5511607546").startswith("-") else "5511607546"

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# TELEGRAMGA XABAR YUBORISH FUNKSIYASI
def send_telegram_notification(order_data):
    try:
        emoji_map = {"Naqd": "💵 Naqd pul", "Karta": "💳 Plastik karta"}
        tolov = emoji_map.get(order_data['payment'], order_data['payment'])
        
        # Xabar matnini tayyorlash
        msg = f"🔔 <b>YANGI BUYURTMA!</b> 🔔\n\n"
        msg += f"👤 <b>Mijoz:</b> {order_data['customer']}\n"
        msg += f"📞 <b>Telefon:</b> {order_data['phone']}\n"
        msg += f"📍 <b>Manzil:</b> {order_data['address'] or 'Kiritilmagan'}\n"
        msg += f"💳 <b>To'lov turi:</b> {tolov}\n\n"
        msg += f"🛒 <b>Buyurtma tarkibi:</b>\n"
        
        for idx, item in enumerate(order_data['items'], 1):
            msg += f"   {idx}. {item['nomi']} - {item['soni']} dona ({item['sub_total']:,} so'm)\n"
            
        msg += f"\n💰 <b>Jami summa:</b> <u>{order_data['total_price']:,} so'm</u>"
        
        # Agar GPS koordinatalari bo'lsa, xabarga link qo'shamiz
        if order_data.get('coords') and order_data['coords'].get('lat'):
            lat = order_data['coords']['lat']
            lon = order_data['coords']['lon']
            msg += f"\n\n📍 <a href='https://www.google.com/maps?q={lat},{lon}'>Google Maps orqali lokatsiyani ko'rish</a>"

        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": CHAT_ID,
            "text": msg,
            "parse_mode": "HTML",
            "disable_web_page_preview": False
        }
        r = requests.post(url, json=payload, timeout=10)
        print(f"Telegram status: {r.status_code}, Response: {r.text}")
    except Exception as e:
        print(f"Telegram jo'natishda xatolik: {e}")

# BAZANI TAYYORLASH
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Salatlar jadvali
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS salatlar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nomi TEXT NOT NULL,
            tavsif TEXT,
            narxi INTEGER NOT NULL,
            toifa TEXT NOT NULL,
            rasm TEXT,
            mavjud INTEGER DEFAULT 1,
            top INTEGER DEFAULT 0
        )
    """)
    
    # top ustuni borligini tekshirish va bo'lmasa qo'shish
    try:
        cursor.execute("SELECT top FROM salatlar LIMIT 1")
    except sqlite3.OperationalError:
        try:
            cursor.execute("ALTER TABLE salatlar ADD COLUMN top INTEGER DEFAULT 0")
            conn.commit()
        except Exception as e:
            print(f"Jadval o'zgartirishda xato: {e}")

    # Toifalar jadvali
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS toifalar (
            kod TEXT PRIMARY KEY,
            nomi TEXT NOT NULL
        )
    """)

    # Buyurtmalar jadvali
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS buyurtmalar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mijoz_nomi TEXT,
            telefon TEXT,
            manzil TEXT,
            tolov_turi TEXT,
            jami_summa INTEGER,
            buyurtma_vaqti TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Buyurtma qilingan mahsulotlar (Batafsil)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS buyurtma_tarkibi (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyurtma_id INTEGER,
            salat_nomi TEXT,
            soni INTEGER,
            sub_total INTEGER,
            FOREIGN KEY(buyurtma_id) REFERENCES buyurtmalar(id)
        )
    """)
    
    # Standart toifalarni kiritish
    cursor.execute("SELECT COUNT(*) FROM toifalar")
    if cursor.fetchone()[0] == 0:
        default_categories = [
            ("milliy", "🇺🇿 Milliy"),
            ("yevropa", "🇪🇺 Yevropa"),
            ("parhezbop", "🥗 Parhezbop")
        ]
        cursor.executemany("INSERT INTO toifalar (kod, nomi) VALUES (?, ?)", default_categories)
        conn.commit()

    # Standart salatlarni kiritish
    cursor.execute("SELECT COUNT(*) FROM salatlar")
    if cursor.fetchone()[0] == 0:
        default_salats = [
            ("🥗 Achchiq-chuquk (Shakarob)", "Yangi pishgan pomidor, piyoz va ko'katlardan tayyorlangan milliy salat", 15000, "milliy", DEFAULT_IMAGE, 1, 1),
            ("🥗 Bahor salati", "Bodring, rediska, tuxum va ko'katlar smetana bilan", 18000, "milliy", DEFAULT_IMAGE, 1, 0),
            ("🥗 Sezar salati", "Tovuq filesi, pishloq va maxsus Sezar sousi", 35000, "yevropa", DEFAULT_IMAGE, 1, 1)
        ]
        cursor.executemany("""
            INSERT INTO salatlar (nomi, tavsif, narxi, toifa, rasm, mavjud, top) 
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, default_salats)
        conn.commit()
        
    conn.close()

init_db()

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


# ==========================================
# 1. FOYDALANUVCHILAR MENYUSI (FRONTEND)
# ==========================================
@app.route('/')
def menu_page():
    user_name = request.args.get('name', '')
    user_phone = request.args.get('phone', '')

    conn = get_db_connection()
    rows = conn.execute("SELECT * FROM salatlar WHERE mavjud = 1").fetchall()
    categories_rows = conn.execute("SELECT * FROM toifalar").fetchall()
    conn.close()

    categories_list = [{"kod": cat['kod'], "nomi": cat['nomi']} for cat in categories_rows]

    menu_data = {}
    for row in rows:
        menu_data[f"salat_{row['id']}"] = {
            "nomi": row['nomi'],
            "tavsif": row['tavsif'],
            "narxi": row['narxi'],
            "toifa": row['toifa'],
            "rasm": row['rasm'] if row['rasm'] else DEFAULT_IMAGE,
            "top": row['top']
        }

    html_menu = """
    <!DOCTYPE html>
    <html lang="uz">
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">
        <title>Anaxon Salatlari</title>
        <script src="https://telegram.org/js/telegram-web-app.js"></script>
        <style>
            :root {
                --main-color: #24b07c;
                --main-gradient: linear-gradient(135deg, #24b07c, #1e9265);
                --bg-color: #f8fafc;
                --card-bg: #ffffff;
                --text-color: #0f172a;
                --hint-color: #64748b;
                --accent-color: #ff4757;
                --fire-color: #ff9f43;
                --gold-glow: 0 0 15px #ffa502, 0 0 30px #ff4757;
            }
            body {
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                background-color: var(--bg-color);
                color: var(--text-color);
                margin: 0;
                padding: 12px 12px 120px 12px;
                -webkit-tap-highlight-color: transparent;
                overflow-x: hidden;
            }
            
            /* BRAND DISPLAY WITH LOGO FILE */
            .brand-bar {
                display: flex;
                align-items: center;
                gap: 14px;
                margin: 20px auto;
                max-width: 480px;
                background: white;
                padding: 12px 16px;
                border-radius: 20px;
                box-shadow: 0 4px 20px rgba(15, 23, 42, 0.03);
            }
            .brand-logo {
                width: 54px;
                height: 54px;
                border-radius: 16px;
                overflow: hidden;
                display: flex;
                align-items: center;
                justify-content: center;
                box-shadow: 0 8px 16px rgba(36, 176, 124, 0.25);
            }
            .brand-logo img {
                width: 100%;
                height: 100%;
                object-fit: cover;
            }
            .brand-text h2 { margin: 0; font-size: 21px; font-weight: 800; letter-spacing: -0.5px; }
            .user-badge {
                font-size: 12px;
                font-weight: 700;
                background: rgba(36, 176, 124, 0.1);
                color: var(--main-color);
                padding: 4px 10px;
                border-radius: 10px;
                margin-top: 5px;
                display: inline-block;
            }
            
            /* SEARCH BOX */
            .search-box-container { max-width: 480px; margin: 0 auto 20px auto; }
            .search-input {
                width: 100%; padding: 15px 18px; border: 1.5px solid #e2e8f0;
                border-radius: 18px; font-size: 15px; outline: none; box-sizing: border-box;
                background-color: white; transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
                box-shadow: 0 4px 10px rgba(0,0,0,0.01);
            }
            .search-input:focus {
                border-color: var(--main-color);
                box-shadow: 0 8px 20px rgba(36, 176, 124, 0.12);
            }

            /* CATEGORY TABS */
            .tabs-container {
                display: flex; gap: 8px; max-width: 480px; margin: 0 auto 20px auto;
                overflow-x: auto; padding-bottom: 6px; scrollbar-width: none;
            }
            .tabs-container::-webkit-scrollbar { display: none; }
            .tab-btn {
                background: white; border: none; padding: 12px 18px;
                border-radius: 24px; font-weight: 700; font-size: 13px;
                color: var(--text-color); cursor: pointer; white-space: nowrap;
                box-shadow: 0 2px 8px rgba(0,0,0,0.02); transition: all 0.25s ease;
            }
            .tab-btn.active {
                background: var(--main-gradient); color: white;
                box-shadow: 0 8px 16px rgba(36, 176, 124, 0.25);
            }
            
            /* 🔥 ULTRA NEON FIRE BADGE EFFECT */
            .top-badge {
                position: absolute; top: 14px; left: 14px;
                background: linear-gradient(135deg, #ff1f4b, #ff9f43);
                color: white; font-size: 11px; font-weight: 900;
                padding: 6px 14px; border-radius: 30px;
                display: flex; align-items: center; gap: 6px;
                z-index: 5;
                box-shadow: var(--gold-glow);
                letter-spacing: 0.5px;
                animation: firePulse 1.2s infinite alternate cubic-bezier(0.4, 0, 0.2, 1);
            }
            @keyframes firePulse {
                0% { transform: scale(1); box-shadow: 0 0 8px #ff1f4b, 0 0 15px #ff9f43; }
                100% { transform: scale(1.08); box-shadow: 0 0 18px #ff1f4b, 0 0 35px #ff9f43, 0 0 45px #ff1f4b; }
            }

            /* MENU CARDS */
            .menu-container { max-width: 480px; margin: 0 auto; }
            .card {
                background: var(--card-bg); border-radius: 24px;
                overflow: hidden; margin-bottom: 20px;
                box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04);
                position: relative; transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
            }
            .card.added-anim {
                animation: popCard 0.45s cubic-bezier(0.175, 0.885, 0.32, 1.275);
            }
            @keyframes popCard {
                0% { transform: scale(1); }
                40% { transform: scale(0.95); border-color: var(--main-color); }
                100% { transform: scale(1); }
            }
            .card-img { width: 100%; height: 190px; object-fit: cover; }
            .card-body { padding: 18px; }
            .card-title { font-size: 19px; font-weight: 800; margin: 0 0 6px 0; letter-spacing: -0.3px; }
            .card-desc { font-size: 13.5px; color: var(--hint-color); margin: 0 0 16px 0; line-height: 1.45; }
            .card-footer { display: flex; justify-content: space-between; align-items: center; }
            .price { font-size: 20px; font-weight: 900; color: var(--main-color); }
            
            /* COUNTERS */
            .counter { display: flex; align-items: center; background: #f1f5f9; border-radius: 30px; padding: 4px; }
            .counter-btn {
                width: 38px; height: 38px; border: none; background: #ffffff;
                border-radius: 50%; font-size: 20px; font-weight: bold; cursor: pointer;
                display: flex; align-items: center; justify-content: center;
                box-shadow: 0 3px 8px rgba(0,0,0,0.06); transition: 0.15s;
            }
            .counter-btn:active { transform: scale(0.85); }
            .btn-add {
                background: var(--main-gradient); color: white; border: none;
                padding: 12px 24px; border-radius: 30px; font-weight: 800;
                font-size: 14px; cursor: pointer; transition: all 0.2s;
                box-shadow: 0 6px 12px rgba(36, 176, 124, 0.2);
            }
            .btn-add:active { transform: scale(0.92); }

            /* FAB */
            .cart-fab-container {
                position: fixed; bottom: 30px; right: 20px;
                z-index: 999; display: none;
            }
            .cart-fab {
                width: 68px; height: 68px; border-radius: 50%;
                background: var(--main-gradient); border: none;
                box-shadow: 0 10px 30px rgba(36, 176, 124, 0.45);
                cursor: pointer; display: flex; align-items: center;
                justify-content: center; position: relative;
                transition: transform 0.25s cubic-bezier(0.175, 0.885, 0.32, 1.275);
            }
            .cart-fab svg { width: 30px; height: 30px; fill: white; }
            .cart-badge {
                position: absolute; top: -4px; right: -4px;
                background: var(--accent-color); color: white;
                font-size: 12px; font-weight: 800; width: 26px; height: 26px;
                border-radius: 50%; display: flex; align-items: center;
                justify-content: center; border: 2.5px solid white;
                box-shadow: 0 4px 10px rgba(255, 71, 87, 0.4);
            }
            .cart-bounce {
                animation: bounceCart 0.5s cubic-bezier(0.175, 0.885, 0.32, 1.35);
            }
            @keyframes bounceCart {
                0% { transform: scale(1); }
                50% { transform: scale(1.35); }
                100% { transform: scale(1); }
            }

            /* BUYURTMA OYNASI */
            .modal-overlay {
                position: fixed; top: 0; left: 0; right: 0; bottom: 0;
                background: rgba(15, 23, 42, 0.6); display: none; z-index: 1000;
                justify-content: center; align-items: flex-end; backdrop-filter: blur(8px);
                transition: opacity 0.3s ease;
            }
            .modal-content {
                width: 100%; max-width: 480px; background: white;
                border-top-left-radius: 32px; border-top-right-radius: 32px;
                padding: 26px 20px 45px 20px; box-sizing: border-box;
                animation: slideUp 0.4s cubic-bezier(0.16, 1, 0.3, 1); 
                max-height: 88vh; overflow-y: auto;
            }
            @keyframes slideUp { from { transform: translateY(100%); } to { transform: translateY(0); } }
            .modal-title { font-size: 21px; font-weight: 800; margin-bottom: 22px; display: flex; justify-content: space-between; align-items: center; letter-spacing: -0.5px; }
            .close-btn { background: #f1f5f9; border: none; width: 36px; height: 36px; border-radius: 50%; font-size: 18px; cursor: pointer; font-weight: bold; display: flex; align-items: center; justify-content: center; }
            .form-group { margin-bottom: 18px; }
            .form-group label { display: block; font-size: 13.5px; font-weight: 700; color: var(--hint-color); margin-bottom: 8px; }
            .cart-summary { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 18px; padding: 18px; margin-bottom: 22px; }
            .summary-item { display: flex; justify-content: space-between; font-size: 14.5px; margin-bottom: 10px; }
            .summary-total { display: flex; justify-content: space-between; font-size: 17px; font-weight: 900; border-top: 1.5px dashed #cbd5e1; padding-top: 12px; margin-top: 12px; color: var(--main-color); }
            .form-input { width: 100%; padding: 14px 16px; border: 1.5px dashed #cbd5e1; border-radius: 14px; font-size: 15px; outline: none; box-sizing: border-box; margin-bottom: 10px; background-color: #f8fafc; transition: 0.2s; }
            .form-input:focus { border-color: var(--main-color); border-style: solid; background-color: white; }
            .payment-selector { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
            .pay-card { border: 1.5px solid #e2e8f0; border-radius: 14px; padding: 14px; text-align: center; cursor: pointer; font-weight: 700; transition: 0.2s; }
            .pay-card.selected { border-color: var(--main-color); background: rgba(36, 176, 124, 0.08); color: var(--main-color); }
            .loc-btn { width: 100%; background: #e2e8f0; color: var(--text-color); border: none; padding: 14px; border-radius: 14px; font-weight: 700; cursor: pointer; transition: 0.2s; }
            .loc-btn.success { background: rgba(36, 176, 124, 0.15); color: var(--main-color); }
            .btn-submit { width: 100%; background: var(--main-gradient); color: white; border: none; padding: 18px; border-radius: 18px; font-size: 16px; font-weight: 800; cursor: pointer; box-shadow: 0 8px 24px rgba(36, 176, 124, 0.25); }

            /* SUCCESS SCREEN OVERLAY & DESIGN */
            .success-overlay {
                position: fixed; top: 0; left: 0; right: 0; bottom: 0;
                background: #ffffff; display: none; z-index: 2000;
                flex-direction: column; align-items: center; justify-content: center;
                padding: 30px; box-sizing: border-box; text-align: center;
                animation: fadeIn 0.4s ease-out;
            }
            @keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
            .success-logo-container {
                width: 120px; height: 120px; border-radius: 30px;
                overflow: hidden; box-shadow: 0 15px 35px rgba(36, 176, 124, 0.3);
                margin-bottom: 30px;
            }
            .success-logo-container img { width: 100%; height: 100%; object-fit: cover; }
            .success-icon-badge {
                width: 80px; height: 80px; border-radius: 50%;
                background: #e2fbe9; display: flex; align-items: center;
                justify-content: center; margin: 0 auto 24px auto;
                animation: popIcon 0.6s cubic-bezier(0.175, 0.885, 0.32, 1.275);
            }
            @keyframes popIcon { from { transform: scale(0); } to { transform: scale(1); } }
            .success-icon-badge svg { width: 44px; height: 44px; fill: #24b07c; }
            .success-title { font-size: 26px; font-weight: 900; color: #0f172a; margin: 0 0 12px 0; letter-spacing: -0.5px; }
            .success-desc { font-size: 16px; color: var(--hint-color); max-width: 320px; line-height: 1.5; margin: 0 0 35px 0; }
            .btn-group-success { display: flex; flex-direction: column; gap: 12px; width: 100%; max-width: 320px; }
            .btn-success-action {
                width: 100%; padding: 16px; border-radius: 16px; font-size: 15px;
                font-weight: 800; border: none; cursor: pointer; text-decoration: none;
                display: flex; align-items: center; justify-content: center; gap: 10px;
                box-sizing: border-box; transition: transform 0.2s;
            }
            .btn-success-action:active { transform: scale(0.96); }
            .btn-back-menu { background: var(--main-gradient); color: white; box-shadow: 0 6px 18px rgba(36, 176, 124, 0.2); }
            .btn-instagram { background: linear-gradient(45deg, #f09433 0%, #e6683c 25%, #dc2743 50%, #cc2366 75%, #bc1888 100%); color: white; box-shadow: 0 6px 18px rgba(220, 39, 67, 0.25); }
        </style>
    </head>
    <body>

        <div class="brand-bar">
            <div class="brand-logo">
                <img src="{{ logo_path }}" alt="Logo" onerror="this.outerHTML='🥗'">
            </div>
            <div class="brand-text">
                <h2>Anaxon Salatlari</h2>
                <div id="user-display-badge" class="user-badge">Yuklanmoqda...</div>
            </div>
        </div>

        <!-- QIDIRUV -->
        <div class="search-box-container">
            <input type="text" id="search-bar" class="search-input" placeholder="🔍 Istalgan salatni qidiring..." oninput="handleSearch()">
        </div>

        <!-- DINAMIK TOIFALAR -->
        <div class="tabs-container" id="tabs-box">
            <button class="tab-btn active" id="tab-barchasi" onclick="filterCategory('barchasi')">✨ Barchasi</button>
            <button class="tab-btn" id="tab-ommabop" onclick="filterCategory('ommabop')">🔥 Ommabop</button>
            {% for cat in categories %}
                <button class="tab-btn" id="tab-{{ cat.kod }}" onclick="filterCategory('{{ cat.kod }}')">{{ cat.nomi }}</button>
            {% endfor %}
        </div>

        <!-- MENYU KONTEYNERI -->
        <div class="menu-container" id="menu-container"></div>

        <!-- FAB -->
        <div class="cart-fab-container" id="cart-fab-box">
            <button class="cart-fab" id="cart-fab-btn" onclick="openCheckout()">
                <svg viewBox="0 0 24 24">
                    <path d="M7 18c-1.1 0-1.99.9-1.99 2S5.9 22 7 22s2-.9 2-2-.9-2-2-2zM1 2v2h2l3.6 7.59-1.35 2.45c-.16.28-.25.61-.25.96 0 1.1.9 2 2 2h12v-2H7.42c-.14 0-.25-.11-.25-.25l.03-.12.9-1.63h7.45c.75 0 1.41-.41 1.75-1.03l3.58-6.49c.08-.14.12-.31.12-.48 0-.55-.45-1-1-1H5.21l-.94-2H1zm16 16c-1.1 0-1.99.9-1.99 2s.89 2 1.99 2 2-.9 2-2-.9-2-2-2z"/>
                </svg>
                <div class="cart-badge" id="cart-count-badge">0</div>
            </button>
        </div>

        <!-- BUYURTMA OYNASI -->
        <div id="checkout-modal" class="modal-overlay">
            <div class="modal-content">
                <div class="modal-title">
                    <span>🛒 Buyurtma rasmiylashtirish</span>
                    <button class="close-btn" onclick="closeCheckout()">×</button>
                </div>
                <div class="form-group">
                    <label>Siz tanlagan salatlar</label>
                    <div class="cart-summary" id="modal-cart-summary"></div>
                </div>
                <div class="form-group">
                    <label>Xaridor ma'lumotlari</label>
                    <input type="text" id="user-name-checkout" class="form-input" style="background-color: white;" placeholder="Ismingiz (ixtiyoriy)">
                    <input type="tel" id="user-phone" class="form-input" style="background-color: white;" placeholder="Telefon raqamingiz">
                </div>
                <div class="form-group">
                    <label>Yetkazib berish manzili</label>
                    <button type="button" class="loc-btn" id="geo-btn" onclick="getLocation()">
                        📍 Lokatsiyani yuborish (GPS)
                    </button>
                    <input type="text" id="user-address" class="form-input" placeholder="Yoki manzilni o'zingiz yozing..." style="margin-top: 10px; background-color: white;">
                </div>
                <div class="form-group">
                    <label>To'lov turi</label>
                    <div class="payment-selector">
                        <div class="pay-card selected" id="pay-cash" onclick="selectPayment('Naqd')">💵 Naqd pul</div>
                        <div class="pay-card" id="pay-card" onclick="selectPayment('Karta')">💳 Plastik karta</div>
                    </div>
                </div>
                <button class="btn-submit" onclick="finishOrder()">Buyurtmani jo'natish</button>
            </div>
        </div>

        <!-- SUCCESS SCREEN OVERLAY (BUYURTMANGIZ UCHUN RAHMAT!) -->
        <div id="success-screen" class="success-overlay">
            <div class="success-logo-container">
                <img src="{{ logo_path }}" alt="Logo" onerror="this.outerHTML='🥗'">
            </div>
            <div class="success-icon-badge">
                <svg viewBox="0 0 24 24">
                    <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/>
                </svg>
            </div>
            <h1 class="success-title">Buyurtmangiz uchun rahmat!</h1>
            <p class="success-desc">Buyurtmangiz muvaffaqiyatli qabul qilindi. Tez orada siz bilan bog'lanamiz!</p>
            <div class="btn-group-success">
                <button class="btn-success-action btn-back-menu" onclick="restartMenu()">🥗 Menyuga qaytish</button>
                <a href="https://www.instagram.com/anahon_salat" target="_blank" class="btn-success-action btn-instagram">
                    📸 Bizni Instagramda kuzating
                </a>
            </div>
        </div>

        <script>
            const tg = window.Telegram.WebApp;
            if (tg) { tg.expand(); tg.ready(); }

            const queryName = "{{ user_name }}";
            const queryPhone = "{{ user_phone }}";

            function setupUser() {
                if (queryName && queryPhone) {
                    localStorage.setItem('user_name', queryName);
                    localStorage.setItem('user_phone', queryPhone);
                }
                const name = localStorage.getItem('user_name') || "";
                const phone = localStorage.getItem('user_phone') || "";
                if (name) {
                    document.getElementById('user-display-badge').innerText = "👤 " + name;
                    document.getElementById('user-name-checkout').value = name;
                } else {
                    document.getElementById('user-display-badge').innerText = "👤 Mehmon";
                }
                if (phone) { document.getElementById('user-phone').value = phone; }
            }

            const menu = {{ menu_data | tojson }};
            let cart = {};
            let selectedPaymentType = "Naqd";
            let userCoordinates = null;
            let currentFilter = "barchasi";
            let searchQuery = "";

            const container = document.getElementById('menu-container');

            function renderMenu() {
                container.innerHTML = "";
                let hasItems = false;
                for (let key in menu) {
                    const item = menu[key];
                    
                    if (currentFilter === 'ommabop' && item.top !== 1) continue;
                    if (currentFilter !== 'barchasi' && currentFilter !== 'ommabop' && item.toifa !== currentFilter) continue;
                    
                    if (searchQuery !== "" && !item.nomi.toLowerCase().includes(searchQuery.toLowerCase()) && !item.tavsif.toLowerCase().includes(searchQuery.toLowerCase())) {
                        continue;
                    }

                    hasItems = true;
                    const card = document.createElement('div');
                    card.className = 'card';
                    card.id = `card-id-${key}`;
                    
                    let topBadgeHtml = item.top === 1 ? `<div class="top-badge">🔥 OMMABOP</div>` : '';

                    card.innerHTML = `
                        ${topBadgeHtml}
                        <img class="card-img" src="${item.rasm}" alt="${item.nomi}" onerror="this.src='https://images.unsplash.com/photo-1540420773420-3366772f4999?w=500'">
                        <div class="card-body">
                            <div class="card-title">${item.nomi}</div>
                            <div class="card-desc">${item.tavsif}</div>
                            <div class="card-footer">
                                <div class="price">${item.narxi.toLocaleString()} so'm</div>
                                <div id="action-${key}">
                                    <button class="btn-add" onclick="increment('${key}')">Qo'shish</button>
                                </div>
                            </div>
                        </div>
                    `;
                    container.appendChild(card);
                    updateUI(key, false);
                }
                if(!hasItems) {
                    container.innerHTML = `<div style="text-align:center; padding: 40px 10px; color: var(--hint-color);">Salat topilmadi.</div>`;
                }
            }

            function handleSearch() {
                searchQuery = document.getElementById('search-bar').value;
                renderMenu();
            }

            function filterCategory(category) {
                currentFilter = category;
                document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
                const targetBtn = document.getElementById(`tab-${category}`);
                if (targetBtn) targetBtn.classList.add('active');
                renderMenu();
            }

            function updateUI(key, withAnim = true) {
                const count = cart[key] || 0;
                const actionDiv = document.getElementById(`action-${key}`);
                if (!actionDiv) return;
                
                if (count > 0) {
                    actionDiv.innerHTML = `
                        <div class="counter">
                            <button class="counter-btn" onclick="decrement('${key}')">−</button>
                            <span style="margin: 0 12px; font-weight: bold;">${count}</span>
                            <button class="counter-btn" onclick="increment('${key}')">+</button>
                        </div>
                    `;
                } else {
                    actionDiv.innerHTML = `<button class="btn-add" onclick="increment('${key}')">Qo'shish</button>`;
                }
                updateCartFab(withAnim);
            }

            function increment(key) {
                cart[key] = (cart[key] || 0) + 1;
                
                const card = document.getElementById(`card-id-${key}`);
                if(card) {
                    card.classList.remove('added-anim');
                    void card.offsetWidth; 
                    card.classList.add('added-anim');
                }
                
                updateUI(key, true);
            }

            function decrement(key) {
                if (cart[key] > 0) {
                    cart[key]--;
                    if (cart[key] === 0) delete cart[key];
                }
                updateUI(key, true);
            }

            function updateCartFab(withAnim) {
                let uniqueItems = 0;
                for (let key in cart) {
                    if(cart[key] > 0) uniqueItems += cart[key];
                }
                
                const fabBox = document.getElementById('cart-fab-box');
                const badge = document.getElementById('cart-count-badge');
                const fabBtn = document.getElementById('cart-fab-btn');

                if (uniqueItems > 0) {
                    badge.innerText = uniqueItems;
                    fabBox.style.display = 'block';
                    
                    if (withAnim) {
                        fabBtn.classList.remove('cart-bounce');
                        void fabBtn.offsetWidth; 
                        fabBtn.classList.add('cart-bounce');
                    }
                } else {
                    fabBox.style.display = 'none';
                }
            }

            function buildCartSummary() {
                const summaryDiv = document.getElementById('modal-cart-summary');
                summaryDiv.innerHTML = "";
                let total = 0;
                for (let key in cart) {
                    const item = menu[key];
                    const count = cart[key];
                    const subtotal = item.narxi * count;
                    total += subtotal;
                    const row = document.createElement('div');
                    row.className = 'summary-item';
                    row.innerHTML = `<span>${item.nomi} <b>x${count}</b></span><span>${subtotal.toLocaleString()} so'm</span>`;
                    summaryDiv.appendChild(row);
                }
                const totalRow = document.createElement('div');
                totalRow.className = 'summary-total';
                totalRow.innerHTML = `<span>Jami:</span><span>${total.toLocaleString()} so'm</span>`;
                summaryDiv.appendChild(totalRow);
            }

            function openCheckout() { buildCartSummary(); document.getElementById('checkout-modal').style.display = 'flex'; }
            function closeCheckout() { document.getElementById('checkout-modal').style.display = 'none'; }
            
            function selectPayment(type) {
                selectedPaymentType = type;
                if (type === 'Naqd') {
                    document.getElementById('pay-cash').className = 'pay-card selected';
                    document.getElementById('pay-card').className = 'pay-card';
                } else {
                    document.getElementById('pay-cash').className = 'pay-card';
                    document.getElementById('pay-card').className = 'pay-card selected';
                }
            }

            function getLocation() {
                const geoBtn = document.getElementById('geo-btn');
                if (navigator.geolocation) {
                    geoBtn.innerText = "⌛ Aniqlanmoqda...";
                    navigator.geolocation.getCurrentPosition(
                        (position) => {
                            userCoordinates = { lat: position.coords.latitude, lon: position.coords.longitude };
                            geoBtn.innerText = "✅ Lokatsiya belgilandi!";
                            geoBtn.className = "loc-btn success";
                        },
                        (error) => { alert("Lokatsiya aniqlanmadi."); geoBtn.innerText = "❌ Xatolik"; }
                    );
                }
            }

            function finishOrder() {
                const name = document.getElementById('user-name-checkout').value || "Mehmon";
                const phone = document.getElementById('user-phone').value;
                const address = document.getElementById('user-address').value;

                if (!phone) { alert("Telefon raqamingizni kiriting!"); return; }
                if (!address && !userCoordinates) { alert("Manzil kiriting yoki lokatsiya yuboring!"); return; }

                let items = [];
                let total = 0;
                for (let key in cart) {
                    let subTotal = cart[key] * menu[key].narxi;
                    items.push({ nomi: menu[key].nomi, soni: cart[key], sub_total: subTotal });
                    total += subTotal;
                }

                const orderData = {
                    items: items, total_price: total, customer: name, phone: phone,
                    payment: selectedPaymentType, address: address, coords: userCoordinates
                };

                localStorage.setItem('user_name', name);
                localStorage.setItem('user_phone', phone);

                fetch('/save_order_for_report', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(orderData)
                }).then(res => res.json()).then(data => {
                    closeCheckout();
                    document.getElementById('success-screen').style.display = 'flex';
                }).catch(err => {
                    console.error(err);
                    closeCheckout();
                    document.getElementById('success-screen').style.display = 'flex';
                });
            }

            function restartMenu() {
                cart = {};
                updateCartFab(false);
                document.getElementById('success-screen').style.display = 'none';
                renderMenu();
            }

            setupUser();
            renderMenu();
        </script>
    </body>
    </html>
    """
    return render_template_string(html_menu, menu_data=menu_data, categories=categories_list, user_name=user_name, user_phone=user_phone, logo_path=LOGO_PATH)


# BUYURTMANI BAZADA SAQLASH APISI + TELEGRAM BOTGA INTEGRATSIYA
@app.route('/save_order_for_report', methods=['POST'])
def save_order_for_report():
    data = request.get_json()
    if not data:
        return {"status": "error", "message": "No data provided"}, 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO buyurtmalar (mijoz_nomi, telefon, manzil, tolov_turi, jami_summa)
            VALUES (?, ?, ?, ?, ?)
        """, (data['customer'], data['phone'], data['address'] or "Lokatsiya yuborildi", data['payment'], data['total_price']))
        order_id = cursor.lastrowid

        for item in data['items']:
            cursor.execute("""
                INSERT INTO buyurtma_tarkibi (buyurtma_id, salat_nomi, soni, sub_total)
                VALUES (?, ?, ?, ?)
            """, (order_id, item['nomi'], item['soni'], item['sub_total']))
            
        conn.commit()
        
        # Telegram Botga xabar yuborish
        send_telegram_notification(data)
        
    except Exception as e:
        conn.rollback()
        return {"status": "error", "message": str(e)}, 500
    finally:
        conn.close()
        
    return {"status": "ok", "order_id": order_id}


# ==========================================
# 2. EXCEL HISOBOT YUKLAB OLISH FUNKSIYASI
# ==========================================
@app.route('/admin/export_excel')
def export_excel():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_page'))

    conn = get_db_connection()
    report_data = conn.execute("""
        SELECT salat_nomi, SUM(soni) as jami_soni, SUM(sub_total) as jami_tushum 
        FROM buyurtma_tarkibi 
        GROUP BY salat_nomi
        ORDER BY jami_soni DESC
    """).fetchall()
    conn.close()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Mahsulotlar Sotuv Hisoboti"
    ws.views.sheetView[0].showGridLines = True

    header_fill = PatternFill(start_color="1B4D3E", end_color="1B4D3E", fill_type="solid") 
    accent_fill = PatternFill(start_color="EAF2F1", end_color="EAF2F1", fill_type="solid") 
    
    font_title = Font(name="Calibri", size=16, bold=True, color="1B4D3E")
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    font_regular = Font(name="Calibri", size=11, bold=False)
    font_total = Font(name="Calibri", size=11, bold=True, color="000000")

    border_thin = Border(
        left=Side(style='thin', color='CCCCCC'),
        right=Side(style='thin', color='CCCCCC'),
        top=Side(style='thin', color='CCCCCC'),
        bottom=Side(style='thin', color='CCCCCC')
    )

    ws.merge_cells('A2:D2')
    ws['A2'] = "🥗 SOTUV HISOBOTI - ANAXON SALATLARI"
    ws['A2'].font = font_title
    ws['A2'].alignment = Alignment(horizontal="center")
    
    headers = ["№", "Salat Nomi", "Sotilgan Soni (dona)", "Umumiy Tushum (so'm)"]
    ws.row_dimensions[4].height = 25
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col_idx, value=header)
        cell.font = font_header
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border_thin

    current_row = 5
    total_qty = 0
    total_revenue = 0

    for idx, row in enumerate(report_data, 1):
        ws.row_dimensions[current_row].height = 20
        
        c1 = ws.cell(row=current_row, column=1, value=idx)
        c2 = ws.cell(row=current_row, column=2, value=row['salat_nomi'])
        c3 = ws.cell(row=current_row, column=3, value=row['jami_soni'])
        c4 = ws.cell(row=current_row, column=4, value=row['jami_tushum'])

        c1.alignment = Alignment(horizontal="center")
        c2.alignment = Alignment(horizontal="left")
        c3.alignment = Alignment(horizontal="right")
        c4.alignment = Alignment(horizontal="right")
        
        c4.number_format = '#,##0" so\'m"'
        c3.number_format = '#,##0'

        for cell in [c1, c2, c3, c4]:
            cell.font = font_regular
            cell.border = border_thin

        total_qty += row['jami_soni']
        total_revenue += row['jami_tushum']
        current_row += 1

    ws.row_dimensions[current_row].height = 22
    t1 = ws.cell(row=current_row, column=1, value="")
    t2 = ws.cell(row=current_row, column=2, value="JAMI:")
    t3 = ws.cell(row=current_row, column=3, value=total_qty)
    t4 = ws.cell(row=current_row, column=4, value=total_revenue)

    t2.alignment = Alignment(horizontal="right")
    t3.alignment = Alignment(horizontal="right")
    t4.alignment = Alignment(horizontal="right")

    t4.number_format = '#,##0" so\'m"'
    t3.number_format = '#,##0'

    for cell in [t1, t2, t3, t4]:
        cell.font = font_total
        cell.fill = accent_fill
        cell.border = border_thin

    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max(max_len + 5, 12)

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    
    return send_file(
        output,
        as_attachment=True,
        download_name="Anaxon_Salatlari_Sotuv_Hisoboti.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


# ==========================================
# 3. ADMIN PANEL (SPA TAB TIZIMI BILAN)
# ==========================================
@app.route('/admin', methods=['GET', 'POST'])
def admin_page():
    if not session.get('admin_logged_in'):
        error_msg = None
        if request.method == 'POST' and 'login_password' in request.form:
            entered_password = request.form['login_password']
            if entered_password == ADMIN_PASSWORD:
                session['admin_logged_in'] = True
                return redirect(url_for('admin_page'))
            else:
                error_msg = "Noto'g'ri parol!"

        login_html = """
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Admin Kirish</title>
            <style>
                body { font-family: sans-serif; background: #f1f2f6; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
                .login-box { background: white; padding: 30px; border-radius: 16px; box-shadow: 0 10px 25px rgba(0,0,0,0.05); width: 100%; max-width: 360px; text-align: center; box-sizing: border-box;}
                h2 { color: #24b07c; margin: 0; font-weight: 800; }
                p { color: #8fa1b2; font-size: 14px; margin-bottom: 24px; }
                input { width: 100%; padding: 14px; border: 1.5px solid #e2e8f0; border-radius: 12px; box-sizing: border-box; margin-bottom: 16px; font-size: 16px; text-align: center; outline: none; }
                button { background: #24b07c; color: white; border: none; padding: 14px; width: 100%; font-weight: bold; border-radius: 12px; cursor: pointer; }
                .error { color: #f85149; font-size: 13px; font-weight: bold; margin-bottom: 16px; }
            </style>
        </head>
        <body>
            <div class="login-box">
                <h2>🔐 Admin Panel</h2>
                <p>Parolni kiriting</p>
                {% if error %}<div class="error">{{ error }}</div>{% endif %}
                <form method="POST">
                    <input type="password" name="login_password" required autofocus>
                    <button type="submit">Kirish</button>
                </form>
            </div>
        </body>
        </html>
        """
        return render_template_string(login_html, error=error_msg)

    conn = get_db_connection()

    # YANGI TOIFA QO'SHISH
    if request.method == 'POST' and 'add_category' in request.form:
        toifa_nomi = request.form['toifa_nomi'].strip()
        toifa_kod = toifa_nomi.lower().replace(" ", "_").replace("🇺🇿", "").replace("🇪🇺", "").replace("🥗", "").strip()
        if toifa_nomi and toifa_kod:
            try:
                conn.execute("INSERT INTO toifalar (kod, nomi) VALUES (?, ?)", (toifa_kod, toifa_nomi))
                conn.commit()
            except sqlite3.IntegrityError:
                pass
        return redirect(url_for('admin_page') + '?tab=toifalar')

    # YANGI SALAT QO'SHISH
    if request.method == 'POST' and 'add_salat' in request.form:
        nomi = request.form['nomi']
        tavsif = request.form['tavsif']
        narxi = int(request.form['narxi'])
        toifa = request.form['toifa']
        
        rasm_url = DEFAULT_IMAGE
        if 'rasm_fayl' in request.files:
            file = request.files['rasm_fayl']
            if file and file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                filename = f"{int(time.time())}_{filename}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                rasm_url = f"/static/uploads/{filename}"

        conn.execute("""
            INSERT INTO salatlar (nomi, tavsif, narxi, toifa, rasm, mavjud, top)
            VALUES (?, ?, ?, ?, ?, 1, 0)
        """, (nomi, tavsif, narxi, toifa, rasm_url))
        conn.commit()
        return redirect(url_for('admin_page') + '?tab=menyu-ro')

    salatlar = conn.execute("SELECT * FROM salatlar").fetchall()
    toifalar = conn.execute("SELECT * FROM toifalar").fetchall()
    
    mahsulot_achoti = conn.execute("""
        SELECT salat_nomi, SUM(soni) as jami_soni, SUM(sub_total) as jami_tushum 
        FROM buyurtma_tarkibi 
        GROUP BY salat_nomi
        ORDER BY jami_soni DESC
    """).fetchall()
    
    conn.close()

    admin_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Admin Panel - Anaxon Salatlari</title>
        <style>
            :root {
                --main-color: #24b07c;
                --main-gradient: linear-gradient(135deg, #24b07c, #1e9265);
                --sidebar-bg: #1e293b;
                --sidebar-active: #24b07c;
                --bg-color: #f8fafc;
            }
            body { 
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; 
                background: var(--bg-color); 
                color: #333; 
                margin: 0; 
                display: flex;
                min-height: 100vh;
            }
            
            /* SIDEBAR DESIGN */
            .sidebar {
                width: 260px;
                background: var(--sidebar-bg);
                color: white;
                position: fixed;
                top: 0;
                bottom: 0;
                left: 0;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
                box-shadow: 4px 0 15px rgba(0,0,0,0.1);
                z-index: 100;
            }
            .sidebar-header {
                padding: 24px;
                border-bottom: 1px solid rgba(255,255,255,0.08);
                text-align: center;
            }
            .sidebar-header h2 {
                color: var(--main-color);
                font-size: 20px;
                margin: 0;
                font-weight: 800;
                letter-spacing: -0.5px;
            }
            .sidebar-menu {
                list-style: none;
                padding: 0;
                margin: 20px 0;
                flex-grow: 1;
            }
            .sidebar-item a {
                display: flex;
                align-items: center;
                gap: 12px;
                padding: 14px 24px;
                color: #94a3b8;
                text-decoration: none;
                font-weight: 600;
                font-size: 14px;
                transition: all 0.25s ease;
                border-left: 4px solid transparent;
                cursor: pointer;
            }
            .sidebar-item a:hover {
                color: white;
                background: rgba(255,255,255,0.03);
            }
            .sidebar-item.active a {
                color: white;
                background: rgba(36, 176, 124, 0.1);
                border-left-color: var(--main-color);
            }
            .sidebar-footer {
                padding: 20px 24px;
                border-top: 1px solid rgba(255,255,255,0.08);
            }
            .btn-logout {
                background: #ffebe9;
                color: #f85149;
                text-decoration: none;
                padding: 10px;
                border-radius: 8px;
                font-weight: bold;
                font-size: 13px;
                display: block;
                text-align: center;
                transition: 0.2s;
            }
            .btn-logout:hover {
                background: #f85149;
                color: white;
            }

            /* MAIN CONTENT */
            .main-content {
                margin-left: 260px;
                padding: 40px;
                flex-grow: 1;
                box-sizing: border-box;
                max-width: calc(100% - 260px);
            }
            .section-tab {
                display: none; /* FAQAT FAOL BO'LIM KO'RINADI (SPA) */
                background: white;
                padding: 30px;
                border-radius: 16px;
                box-shadow: 0 4px 15px rgba(15, 23, 42, 0.03);
                margin-bottom: 35px;
                animation: slideRight 0.35s ease-out;
            }
            @keyframes slideRight {
                from { transform: translateX(15px); opacity: 0; }
                to { transform: translateX(0); opacity: 1; }
            }
            .section-tab.active-tab {
                display: block;
            }
            h3 { 
                margin-top: 0; 
                font-size: 20px; 
                font-weight: 800; 
                color: #0f172a; 
                border-bottom: 2px solid #f1f5f9; 
                padding-bottom: 12px; 
                margin-bottom: 20px;
            }
            
            /* FORM INPUTS */
            .form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 15px; margin-bottom: 15px; }
            input, select, textarea { 
                width: 100%; 
                padding: 12px 14px; 
                border: 1.5px solid #e2e8f0; 
                border-radius: 8px; 
                box-sizing: border-box; 
                outline: none;
                font-size: 14px;
                background: #f8fafc;
                transition: 0.2s;
            }
            input:focus, select:focus, textarea:focus {
                border-color: var(--main-color);
                background: white;
            }
            button[type="submit"] { 
                background: var(--main-gradient); 
                color: white; 
                border: none; 
                padding: 14px 24px; 
                font-weight: bold; 
                border-radius: 8px; 
                cursor: pointer; 
                font-size: 15px;
                box-shadow: 0 4px 10px rgba(36, 176, 124, 0.2);
            }
            button[type="submit"]:hover { background: #1e9265; }
            
            /* TABLES */
            table { width: 100%; border-collapse: collapse; margin-top: 15px; }
            th, td { padding: 14px; text-align: left; border-bottom: 1px solid #f1f5f9; }
            th { background-color: #f8fafc; color: #64748b; font-weight: 700; font-size: 13px; }
            
            /* BADGES */
            .badge { padding: 5px 10px; border-radius: 20px; font-size: 11px; font-weight: 800; text-decoration: none; display: inline-block; }
            .badge-success { background: #e2fbe9; color: #1e7e34; }
            .badge-danger { background: #ffebe9; color: #f85149; }
            .badge-top { background: #fff2e6; color: #ff8c00; border: 1px solid #ff8c00; }
            
            .btn-action { text-decoration: none; padding: 6px 12px; border-radius: 6px; font-size: 12px; font-weight: bold; margin-right: 5px; display: inline-block; }
            .btn-toggle { background: #f1f5f9; color: #475569; }
            .btn-top { background: #fffbeb; color: #d97706; border: 1px solid #f59f00; }
            .btn-top.active { background: #f59f00; color: white; }
            .btn-delete { background: #ffebe9; color: #f85149; }
            
            .toifa-box { background: #f8fafc; padding: 20px; border-radius: 12px; border: 1.5px dashed #cbd5e1; margin-bottom: 20px; }
            .file-input-label { background: #f1f5f9; display: block; padding: 12px; text-align: center; border-radius: 8px; border: 1.5px dashed #94a3b8; cursor: pointer; font-weight: bold; font-size: 14px; }
            
            /* EXCEL CARD */
            .achot-card { background: #f0fff4; border: 1.5px solid #c6f6d5; padding: 24px; border-radius: 16px; margin-bottom: 25px; }
            .btn-excel { background: #1b4d3e; text-decoration: none; display: inline-block; padding: 14px 28px; color: white; font-weight: bold; border-radius: 10px; font-size: 15px; box-shadow: 0 4px 12px rgba(27,77,62,0.25); margin-top: 10px; transition: 0.2s; }
            .btn-excel:hover { background: #13382d; transform: translateY(-2px); }

            @media (max-width: 768px) {
                body { flex-direction: column; }
                .sidebar { width: 100%; position: relative; box-shadow: none; }
                .sidebar-menu { display: flex; flex-wrap: wrap; margin: 0; padding: 10px; gap: 5px; justify-content: center; }
                .sidebar-item a { padding: 8px 12px; border-radius: 6px; border-left: none; }
                .sidebar-item.active a { border-left-color: transparent; background: var(--main-color); color: white; }
                .main-content { margin-left: 0; padding: 20px; max-width: 100%; }
                .form-grid { grid-template-columns: 1fr; }
            }
        </style>
    </head>
    <body>

        <!-- SIDEBAR -->
        <div class="sidebar">
            <div>
                <div class="sidebar-header">
                    <h2>Anaxon Salatlari</h2>
                    <span style="font-size:11px; color:#64748b; font-weight:700;">⚙️ Admin Boshqaruv</span>
                </div>
                <ul class="sidebar-menu">
                    <li class="sidebar-item active" id="tab-btn-menyu-ro">
                        <a onclick="switchTab('menyu-ro')">📋 Menyu Ro'yxati</a>
                    </li>
                    <li class="sidebar-item" id="tab-btn-add-salat">
                        <a onclick="switchTab('add-salat')">➕ Yangi Salat</a>
                    </li>
                    <li class="sidebar-item" id="tab-btn-toifalar">
                        <a onclick="switchTab('toifalar')">📁 Toifalar</a>
                    </li>
                    <li class="sidebar-item" id="tab-btn-achot">
                        <a onclick="switchTab('achot')">📈 Sotuvlar & Excel</a>
                    </li>
                </ul>
            </div>
            <div class="sidebar-footer">
                <a href="/admin/logout" class="btn-logout">🔒 Chiqish</a>
            </div>
        </div>

        <!-- MAIN CONTENT -->
        <div class="main-content">

            <!-- 1-OYNA: MENYU RO'YXATI -->
            <div class="section-tab active-tab" id="tab-content-menyu-ro">
                <h3>📋 Joriy Menyu va Mahsulotlar</h3>
                <table>
                    <thead>
                        <tr>
                            <th>Rasm</th>
                            <th>Nomi</th>
                            <th>Toifa</th>
                            <th>Narxi</th>
                            <th>Holati</th>
                            <th>Amallar</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for salat in salatlar %}
                        <tr>
                            <td><img src="{{ salat.rasm }}" width="55" height="55" style="object-fit:cover; border-radius:10px; box-shadow: 0 4px 10px rgba(0,0,0,0.05);" onerror="this.src='https://images.unsplash.com/photo-1540420773420-3366772f4999?w=500'"></td>
                            <td>
                                <span style="font-size: 15px; font-weight: 800; color: #0f172a;">{{ salat.nomi }}</span>
                                {% if salat.top == 1 %}
                                    <span class="badge badge-top">🔥 TOP</span>
                                {% endif %}
                                <br><small style="color:#64748b; display:inline-block; margin-top:3px;">{{ salat.tavsif }}</small>
                            </td>
                            <td><span style="font-weight:700; font-size:12px; color:#475569;">{{ salat.toifa.upper() }}</span></td>
                            <td><b style="color: var(--main-color);">{{ "{:,}".format(salat.narxi) }} so'm</b></td>
                            <td>
                                {% if salat.mavjud == 1 %}
                                    <span class="badge badge-success">Sotuvda bor</span>
                                {% else %}
                                    <span class="badge badge-danger">Hozircha yo'q</span>
                                {% endif %}
                            </td>
                            <td>
                                <a href="/admin/toggle/{{ salat.id }}" class="btn-action btn-toggle">🔄 Holat</a>
                                
                                {% if salat.top == 1 %}
                                    <a href="/admin/top/{{ salat.id }}" class="btn-action btn-top active">🔥 Topdan olish</a>
                                {% else %}
                                    <a href="/admin/top/{{ salat.id }}" class="btn-action btn-top">🔥 Topga qo'shish</a>
                                {% endif %}

                                <a href="/admin/delete/{{ salat.id }}" class="btn-action btn-delete" onclick="return confirm('Bu salatni o\'chirishni xohlaysizmi?')">❌ O'chirish</a>
                            </td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>

            <!-- 2-OYNA: YANGI SALAT QO'SHISH -->
            <div class="section-tab" id="tab-content-add-salat">
                <h3>🥗 Yangi salat qo'shish</h3>
                <form method="POST" enctype="multipart/form-data">
                    <input type="hidden" name="add_salat" value="1">
                    <div class="form-grid">
                        <div>
                            <label style="font-size:12px; font-weight:700; color:#64748b;">Salat nomi</label>
                            <input type="text" name="nomi" placeholder="Masalan: Sezar salati" required style="margin-top:4px; background: white;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700; color:#64748b;">Narxi (so'mda)</label>
                            <input type="number" name="narxi" placeholder="Masalan: 35000" required style="margin-top:4px; background: white;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700; color:#64748b;">Toifasi</label>
                            <select name="toifa" style="margin-top:4px; background: white;">
                                {% for cat in toifalar %}
                                    <option value="{{ cat.kod }}">{{ cat.nomi }}</option>
                                {% endfor %}
                            </select>
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700; color:#64748b;">Rasm (Fayl yuklash)</label>
                            <div style="margin-top:4px;">
                                <label for="rasm-upload" class="file-input-label">🖼️ Rasm tanlash</label>
                                <input id="rasm-upload" type="file" name="rasm_fayl" accept="image/*" style="display: none;" onchange="document.getElementById('file-chosen').textContent = 'Selektsiya qilindi: ' + this.files[0].name">
                                <span id="file-chosen" style="font-size: 11px; color: var(--main-color); display: block; margin-top: 5px; font-weight: bold;">Rasm yuklanmasa standart rasm bo'ladi</span>
                            </div>
                        </div>
                    </div>
                    <div style="margin-top:15px;">
                        <label style="font-size:12px; font-weight:700; color:#64748b;">Tavsif (Tarkibi, xususiyatlari)</label>
                        <textarea name="tavsif" placeholder="Salat haqida batafsil ma'lumot..." rows="3" required style="margin-top:4px; background: white;"></textarea>
                    </div>
                    <button type="submit" style="margin-top: 20px; width: 100%;">➕ Yangi Salatni Menyuga Qo'shish</button>
                </form>
            </div>

            <!-- 3-OYNA: TOIFALAR -->
            <div class="section-tab" id="tab-content-toifalar">
                <h3>📁 Toifalar boshqaruvi</h3>
                <div class="toifa-box">
                    <h4 style="margin-top:0; margin-bottom:12px; color: #334155;">📁 Yangi toifa qo'shish</h4>
                    <form method="POST" style="display: flex; gap: 10px;">
                        <input type="hidden" name="add_category" value="1">
                        <input type="text" name="toifa_nomi" placeholder="Masalan: 🥬 Parhezbop" required style="flex: 3; background: white;">
                        <button type="submit" style="flex: 1; background: var(--main-gradient); color: white; border: none; font-weight: bold; border-radius: 8px; cursor: pointer;">Toifani qo'shish</button>
                    </form>
                    <div style="margin-top:18px; font-size: 13px; color:#475569;">
                        <b style="display: block; margin-bottom: 8px;">Mavjud faol toifalar:</b> 
                        {% for cat in toifalar %}
                            <span style="background:#e2e8f0; padding:6px 12px; border-radius:30px; margin-right:8px; display:inline-block; margin-top:6px; font-weight: 700;">
                                {{ cat.nomi }} 
                                <a href="/admin/delete_category/{{ cat.kod }}" style="color:#f85149; text-decoration:none; margin-left:8px; font-weight:900;" onclick="return confirm('Toifani o\'chirishni xohlaysizmi?')">×</a>
                            </span>
                        {% endfor %}
                    </div>
                </div>
            </div>

            <!-- 4-OYNA: SOTUV STATISTIKASI VA EXCEL -->
            <div class="section-tab" id="tab-content-achot">
                <h3>📈 Sotuvlar va Excel Hisoboti</h3>
                <div class="achot-card">
                    <h4 style="margin-top: 0; color: #1e7e34; font-size: 18px;">📊 Sotuvlar ko'rsatkichi hisoboti</h4>
                    <p style="margin: 5px 0 15px 0; color: #475569; font-size: 14px;">Mijozlar buyurtma bergan barcha sotilgan mahsulotlar ro'yxatini yuklab olishingiz mumkin.</p>
                    <a href="/admin/export_excel" class="btn-excel">📥 Excel hisobotni yuklab olish</a>
                </div>

                <h4 style="margin-top:25px; margin-bottom:10px; font-weight: 800; color: #1e293b;">Sotilgan mahsulotlar reytingi:</h4>
                {% if achot %}
                <table style="background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 5px rgba(0,0,0,0.02);">
                    <thead>
                        <tr>
                            <th>Salat nomi</th>
                            <th>Sotilgan soni</th>
                            <th>Jami tushum</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for row in achot %}
                        <tr>
                            <td><b>{{ row.salat_nomi }}</b></td>
                            <td><span style="background: #e0f2fe; color: #0369a1; padding: 4px 10px; border-radius: 12px; font-weight: 700; font-size: 12px;">{{ row.jami_soni }} dona</span></td>
                            <td><b style="color: var(--main-color);">{{ "{:,}".format(row.jami_tushum) }} so'm</b></td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
                {% else %}
                <p style="color: #64748b; font-style: italic; background: #f8fafc; padding: 20px; border-radius: 8px; text-align: center;">Hozircha buyurtmalar berilmagan.</p>
                {% endif %}
            </div>

        </div>

        <script>
            // TAB ALMASHTIRISH (SPA)
            function switchTab(tabId) {
                // Barcha bo'limlarni yashirish
                document.querySelectorAll('.section-tab').forEach(el => {
                    el.classList.remove('active-tab');
                });
                // Barcha chap menyularni normal qilish
                document.querySelectorAll('.sidebar-item').forEach(el => {
                    el.classList.remove('active');
                });
                
                // Tanlangan bo'limni ko'rsatish va menyuni faollashtirish
                document.getElementById('tab-content-' + tabId).classList.add('active-tab');
                document.getElementById('tab-btn-' + tabId).classList.add('active');

                // Hashni URL'ga yozib qo'yish
                const urlParams = new URLSearchParams(window.location.search);
                urlParams.set('tab', tabId);
                window.history.replaceState({}, '', window.location.pathname + '?' + urlParams.toString());
            }

            // Sahifa yuklanganda URL'dagi parametr bo'yicha to'g'ri oynani ochish
            window.addEventListener('DOMContentLoaded', () => {
                const urlParams = new URLSearchParams(window.location.search);
                const activeTab = urlParams.get('tab') || 'menyu-ro';
                switchTab(activeTab);
            });
        </script>
    </body>
    </html>
    """
    return render_template_string(admin_html, salatlar=salatlar, toifalar=toifalar, achot=mahsulot_achoti)


# ==========================================
# 4. ADMIN HARAKATLARI
# ==========================================

@app.route('/admin/top/<int:salat_id>')
def admin_top(salat_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_page'))
    conn = get_db_connection()
    salat = conn.execute("SELECT top FROM salatlar WHERE id = ?", (salat_id,)).fetchone()
    if salat:
        yangi_top = 0 if salat['top'] == 1 else 1
        conn.execute("UPDATE salatlar SET top = ? WHERE id = ?", (yangi_top, salat_id))
        conn.commit()
    conn.close()
    return redirect(url_for('admin_page') + '?tab=menyu-ro')

@app.route('/admin/toggle/<int:salat_id>')
def admin_toggle(salat_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_page'))
    conn = get_db_connection()
    salat = conn.execute("SELECT mavjud FROM salatlar WHERE id = ?", (salat_id,)).fetchone()
    if salat:
        yangi_holat = 0 if salat['mavjud'] == 1 else 1
        conn.execute("UPDATE salatlar SET mavjud = ? WHERE id = ?", (yangi_holat, salat_id))
        conn.commit()
    conn.close()
    return redirect(url_for('admin_page') + '?tab=menyu-ro')

@app.route('/admin/delete/<int:salat_id>')
def admin_delete(salat_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_page'))
    conn = get_db_connection()
    conn.execute("DELETE FROM salatlar WHERE id = ?", (salat_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_page') + '?tab=menyu-ro')

@app.route('/admin/delete_category/<string:cat_kod>')
def admin_delete_category(cat_kod):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_page'))
    conn = get_db_connection()
    conn.execute("DELETE FROM toifalar WHERE kod = ?", (cat_kod,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_page') + '?tab=toifalar')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin_page'))


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)