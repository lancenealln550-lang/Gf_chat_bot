import json
import os
import io
import qrcode
from datetime import datetime
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL_ID = int(os.getenv("CHANNEL_ID", "0"))
UPI_ID = os.getenv("UPI_ID", "growthindia299@oksbi")
UPI_NAME = os.getenv("UPI_NAME", "FreeFireStore")
SUCCESS_LINK = os.getenv("SUCCESS_LINK", "https://t.me/YOUR_CHANNEL_LINK_HERE")
REMINDER_INTERVAL = int(os.getenv("REMINDER_INTERVAL", "5"))

# 🎮 MAIN 10 PRODUCT BUTTONS
MAIN_CATEGORIES = [
    ("🔥 H4X ROOT PANNEL", "https://t.me/FF_TEST_00000001/4"),
    ("💎 REZZX MOD ANDROID+IOS", "https://t.me/FF_TEST_00000001/5"),
    ("⚡ DRIP WIRE ANDROID+IOS", "https://t.me/FF_TEST_00000001/6"),
    ("🎁 PRIME HOOK ANDROID", "https://t.me/FF_TEST_00000001/16"),
    ("🏆 FFLUORIT MAGIC ANDROID+IOS", "https://t.me/FF_TEST_00000001/15"),
    ("💯 RAPID CORE ROOT PANNEL", "https://t.me/FF_TEST_00000001/14"),
    ("👑 ELIT HEX NON ROOT PANNEL", "https://t.me/FF_TEST_00000001/10"),
    ("🚀 H4X BODY PANNEL ANDROID", "https://t.me/FF_TEST_00000001/9"),
    ("⭐ ELITE MODZZ MAGICK ", "https://t.me/FF_TEST_00000001/6"),
    ("🎯 MEGA PRIME ANDROID+IOS+PC", "https://t.me/FF_TEST_00000001/12"),
]

# ⏳ SUB-BUTTONS (8 Duration Plans with 4 new details)
DURATIONS = [
    ("⏳ 6 Hours", 49, "⏳ Duration: 6 Hours\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
    ("⏳ 12 Hours", 99, "⏳ Duration: 12 Hours\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
    ("📅 1 Day", 150, "⏳ Duration: 24 Hours (1 Day)\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
    ("📅 3 Days", 300, "⏳ Duration: 3 Days\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
    ("📅 7 Days", 600, "⏳ Duration: 7 Days\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
    ("📅 15 Days", 900, "⏳ Duration: 15 Days\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
    ("📅 20 Days", 1200, "⏳ Duration: 20 Days\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
    ("👑 1 Month", 1500, "⏳ Duration: 1 Month (30 Days)\n🎮 Works On: Free Fire\n🛡️ Anti-Ban\n🔓 Anti-Blacklist\n📱 All Devices Supported\n⚡ Smooth Performance\n🔒 100% Safe & Trusted"),
]

DB_FILE = os.getenv("DB_FILE", "users.json")
users = {}
pending = {}
bot_active = {}
reminder_custom_text = "🔔 <b>REMINDER</b> 🔔\n\n🏪 <b>FREE FIRE STORE</b> Bhai New Anti Ben Pannel Add kiya hun Jaldi dekh /start bhejein"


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


# ─────────────────────── KEYBOARDS ───────────────────────

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🛒 SHOP NOW 🛒", callback_data="shop")],
        [InlineKeyboardButton("🏠 HOME", callback_data="home")]
    ])


def shop_keyboard():
    keyboard = [[InlineKeyboardButton(name, callback_data=f"cat|{i}")] for i, (name, _) in enumerate(MAIN_CATEGORIES)]
    keyboard.append([InlineKeyboardButton("🔙 BACK TO HOME", callback_data="home")])
    return InlineKeyboardMarkup(keyboard)


def duration_keyboard(cat_idx):
    keyboard = []
    for i, (dur_name, price, _) in enumerate(DURATIONS):
        keyboard.append([InlineKeyboardButton(f"{dur_name} - ₹{price}", callback_data=f"buy|{cat_idx}|{i}")])
    # Last do buttons: Demo Video aur Back
    keyboard.append([InlineKeyboardButton("🎬 WATCH DEMO VIDEO", callback_data=f"demo|{cat_idx}")])
    keyboard.append([InlineKeyboardButton("🔙 BACK TO SHOP", callback_data="shop")])
    return InlineKeyboardMarkup(keyboard)


def product_keyboard(cat_idx):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ CONFIRM PAYMENT ✅", callback_data="confirm")],
        [InlineKeyboardButton("🔙 BACK TO DURATIONS", callback_data=f"cat|{cat_idx}")],
        [InlineKeyboardButton("🛒 BACK TO SHOP", callback_data="shop")],
    ])
