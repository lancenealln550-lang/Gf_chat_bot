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

# 🎮 MAIN 10 PRODUCT BUTTONS (Naam baad mein change kar sakte hain)
# Format: (Button Name, Demo Video Link)
MAIN_CATEGORIES = [
    ("🔥 H4X ROOT PANNEL", "https://youtu.be/VIDEO_LINK_1"),
    ("💎 REZZX MOD ANDROID+IOS", "https://youtu.be/VIDEO_LINK_2"),
    ("⚡ DRIP WIRE ANDROID+IOS", "https://youtu.be/VIDEO_LINK_3"),
    ("🎁 PRIME HOOK ANDROID", "https://youtu.be/VIDEO_LINK_4"),
    ("🏆 FFLUORIT MAGIC ANDROID+IOS", "https://youtu.be/VIDEO_LINK_5"),
    ("💯 RAPID CORE ROOT PANNEL", "https://youtu.be/VIDEO_LINK_6"),
    ("👑 ELIT HEX NON ROOT PANNEL", "https://youtu.be/VIDEO_LINK_7"),
    ("🚀 H4X BODY PANNEL ANDROID", "https://youtu.be/VIDEO_LINK_8"),
    ("⭐ ELITE MODZZ MAGICK ", "https://youtu.be/VIDEO_LINK_9"),
    ("🎯 MEGA PRIME ANDROID+IOS+PC", "https://youtu.be/VIDEO_LINK_10"),
]

# ⏳ SUB-BUTTONS (8 Duration + 1 Demo + 1 Back = 10 Buttons)
# Format: (Duration Name, Price, Details)
DURATIONS = [
    ("⏳ 6 Hours", 49, "⏳ Duration: 6 Hours\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
    ("⏳ 12 Hours", 99, "⏳ Duration: 12 Hours\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
    ("📅 1 Day", 150, "⏳ Duration: 24 Hours (1 Day)\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
    ("📅 3 Days", 300, "⏳ Duration: 3 Days\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
    ("📅 7 Days", 600, "⏳ Duration: 7 Days\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
    ("📅 15 Days", 900, "⏳ Duration: 15 Days\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
    ("📅 20 Days", 1200, "⏳ Duration: 20 Days\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
    ("👑 1 Month", 1500, "⏳ Duration: 1 Month (30 Days)\n🎮 Works On: Free Fire\n🛡️ 100% Safe & Trusted"),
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
