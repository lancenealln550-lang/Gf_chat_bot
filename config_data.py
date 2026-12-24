import json
import os
import io
import qrcode
from datetime import datetime

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL_ID = int(os.getenv("CHANNEL_ID", "0"))
UPI_ID = os.getenv("UPI_ID", "growthindia299@oksbi")
UPI_NAME = os.getenv("UPI_NAME", "FreeFireStore")
SUCCESS_LINK = os.getenv("SUCCESS_LINK", "https://t.me/YOUR_CHANNEL_LINK_HERE")
REMINDER_INTERVAL = int(os.getenv("REMINDER_INTERVAL", "5"))

PRODUCTS = [
    ("🔥 99 Rs Pack", 99, "https://youtu.be/VIDEO_LINK_1", "⏳ Duration: 24 Hours\n🎮 Works On: Free Fire\n🔑 Key Type: Premium Key\n🛡️ Safety: 100% Safe"),
    ("💎 149 Rs Pack", 149, "https://youtu.be/VIDEO_LINK_2", "⏳ Duration: 3 Days\n🎮 Works On: Free Fire\n🔑 Key Type: Premium Key\n🛡️ Safety: 100% Safe"),
    ("⚡ 200 Rs Pack", 200, "https://youtu.be/VIDEO_LINK_3", "⏳ Duration: 7 Days\n🎮 Works On: Free Fire\n🔑 Key Type: Elite Key\n🛡️ Safety: 100% Safe"),
    ("🎁 99 Rs Special", 99, "https://youtu.be/VIDEO_LINK_4", "⏳ Duration: 12 Hours\n🎮 Works On: Free Fire\n🔑 Key Type: Special Key\n🛡️ Safety: 100% Safe"),
    ("🏆 149 Rs Premium", 149, "https://youtu.be/VIDEO_LINK_5", "⏳ Duration: 48 Hours\n🎮 Works On: Free Fire\n🔑 Key Type: Premium Key\n🛡️ Safety: 100% Safe"),
    ("💯 199 Rs Deal", 199, "https://youtu.be/VIDEO_LINK_6", "⏳ Duration: 5 Days\n🎮 Works On: Free Fire\n🔑 Key Type: Deal Key\n🛡️ Safety: 100% Safe"),
    ("👑 120 Rs Pack", 120, "https://youtu.be/VIDEO_LINK_7", "⏳ Duration: 24 Hours\n🎮 Works On: Free Fire\n🔑 Key Type: Royal Key\n🛡️ Safety: 100% Safe"),
    ("🚀 180 Rs Pack", 180, "https://youtu.be/VIDEO_LINK_8", "⏳ Duration: 3 Days\n🎮 Works On: Free Fire\n🔑 Key Type: Fast Key\n🛡️ Safety: 100% Safe"),
    ("⭐ 99 Rs Combo", 99, "https://youtu.be/VIDEO_LINK_9", "⏳ Duration: 24 Hours\n🎮 Works On: Free Fire\n🔑 Key Type: Combo Key\n🛡️ Safety: 100% Safe"),
    ("🎯 99 Rs Deal", 99, "https://youtu.be/VIDEO_LINK_10", "⏳ Duration: 18 Hours\n🎮 Works On: Free Fire\n🔑 Key Type: Deal Key\n🛡️ Safety: 100% Safe"),
]

DB_FILE = os.getenv("DB_FILE", "users.json")
users = {}
pending = {}
bot_active = {}
reminder_custom_text = "🔔 <b>REMINDER</b> 🔔\n\n🏪 <b>FREE FIRE STORE</b> abhi online hai!\n👇 Shop karne ke liye /start bhejein"

def load_db():
    global users, bot_active, reminder_custom_text
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r") as f:
                data = json.load(f)
                users = data.get("users", {})
                bot_active = data.get("bot_active", {})
                reminder_custom_text = data.get("reminder_custom_text", reminder_custom_text)
        except Exception:
            users, bot_active = {}, {}

def save_db():
    with open(DB_FILE, "w") as f:
        json.dump({"users": users, "bot_active": bot_active, "reminder_custom_text": reminder_custom_text}, f, ensure_ascii=False, indent=2)

def get_user(uid, name=""):
    uid = str(uid)
    if uid not in users:
        users[uid] = {"name": name or "User", "balance": 0, "joined": datetime.now().strftime("%Y-%m-%d %H:%M")}
        save_db()
    elif name and users[uid].get("name") in (None, "", "User"):
        users[uid]["name"] = name
        save_db()
    return users[uid]

def make_qr(price):
    upi_link = f"upi://pay?pa={UPI_ID}&pn={UPI_NAME}&am={price}&cu=INR"
    img = qrcode.make(upi_link)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    buf.name = f"qr_{price}.png"
    return buf

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🛒 SHOP NOW 🛒", callback_data="shop")],
        [InlineKeyboardButton("🏠 HOME", callback_data="home")]
    ])

def shop_keyboard():
    keyboard = [[InlineKeyboardButton(name, callback_data=f"detail|{i}")] for i, (name, _, _, _) in enumerate(PRODUCTS)]
    keyboard.append([InlineKeyboardButton("🔙 BACK TO HOME", callback_data="home")])
    return InlineKeyboardMarkup(keyboard)

def detail_keyboard(idx):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 WATCH DEMO VIDEO", callback_data=f"demo|{idx}")],
        [InlineKeyboardButton("💳 CONTINUE PAYMENT 💳", callback_data=f"buy|{idx}")],
        [InlineKeyboardButton("🔙 BACK TO SHOP", callback_data="shop")],
        [InlineKeyboardButton("🏠 HOME", callback_data="home")],
    ])

def product_keyboard(idx):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ CONFIRM PAYMENT ✅", callback_data="confirm")],
        [InlineKeyboardButton("🔙 BACK TO DETAIL", callback_data=f"detail|{idx}")],
        [InlineKeyboardButton("🛒 BACK TO SHOP", callback_data="shop")],
    ])
