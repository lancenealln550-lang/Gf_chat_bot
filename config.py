import os
import io
import time
import threading
import sqlite3
import qrcode
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
UPI_ID = os.getenv("UPI_ID", "BHARATPE2G0D0I8G5N41361@unitype").strip()

# ========== Channels & Admin ==========
CHANNEL_ID = -1005798692089        # Approve/Reject & Support Channel
PROOF_CHANNEL_ID = -1006048955576  # Proof Channel
ADMIN_ID = 8281475034

# ========== Links ==========
PROOF_LINK = "https://t.me/+VUt74eOF5GxlNDU1"
BOT_START_LINK = "https://t.me/Dark_desi_bot?start=475211933"

# ========== Images ==========
IMG1_URL = "https://raw.githubusercontent.com/lancenealln550-lang/Gf_chat_bot/main/images/image1.jpg"
IMG2_URL = "https://raw.githubusercontent.com/lancenealln550-lang/Gf_chat_bot/main/images/image2.jpeg"

# ========== DEMO MEDIA (2 Photo + 2 Video) ==========
DEMO_PHOTOS = [
    IMG1_URL,AgACAgUAAxkBAAIdIGs4cQspbimPK_We22_7KOceZMV_AAIcFGsbeyPIVeUFNaKTnfFyAQADAgADeQADPQQ
    IMG2_URL,AgACAgUAAxkBAAIdI2s4cSFkdgpGozvX8QfTaeesnvV8AAIeFGsbeyPIVeNA80W0PqLwAQADAgADeQADPQQ
]
# Video file_id lene ke liye bot ko video bhejo, reply me /getid likho
DEMO_VIDEOS = [
    # "BAACAgUAAxkBAAIdCGs4b0jf9X4GpomkcQQht4STc655AAIgGAACc6UIV7o4uWL6ddiePQQ...",
    # "BAACAgUAAxkBAAIdC2s4b8sWtDAGGDFGEGweMbgKw66BAAI4HAACe3KJVj3UnaMAAaFM6z0E...",
]

# ========== Plans ==========
PLANS = [
    {"price": 79,  "name": "𝐈𝐍𝐃𝐈𝐀𝐍 𝐃𝐄𝐒𝐈 𝐕𝐈𝐋𝐋𝐀𝐆𝐄 𝐆𝐈𝐑𝐋",           "desc": "Full Collection Access"},
    {"price": 69,  "name": "𝐁𝐇𝐀𝐈 𝐁𝐄𝐇𝐄𝐍 𝐌𝐎𝐌 𝐒𝐔𝐍 𝐕𝐈𝐃𝐄𝐎𝐒 𝐏𝐀𝐂𝐊𝐀𝐆𝐄",  "desc": "Single Video Collection"},
    {"price": 179, "name": "𝐑@𝐏𝐄 𝐂𝐎𝐋𝐋𝐄𝐂𝐓𝐈𝐎𝐍",                      "desc": "Premium Pack Access"},
    {"price": 169, "name": "𝐇𝐈𝐃𝐃𝐄𝐍 𝐒𝐏𝐘 𝐂𝐀𝐌𝐄𝐑𝐀",                    "desc": "VIP Collection Access"},
    {"price": 300, "name": "𝐀𝐋𝐋 𝐕𝐈𝐃𝐄𝐎𝐒 𝐀𝐊 𝐒𝐀𝐓𝐇",                   "desc": "All Videos Full Access"},
    {"price": 98,  "name": "𝐀𝐋𝐋 𝐕𝐈𝐑𝐄𝐋 𝐕𝐈𝐃𝐄𝐎𝐒",                     "desc": "Trending Videos Access"},
    {"price": 149, "name": "€𝐇𝐈𝐋𝐃 𝐕𝐈𝐃𝐄𝐎𝐒 𝐏𝐀𝐂𝐊𝐀𝐆𝐄",                "desc": "Exclusive Hits Access"},
    {"price": 208, "name": "𝐈𝐍𝐒𝐓𝐀𝐆𝐑𝐀𝐌 𝐈𝐍𝐃𝐈𝐀𝐍 𝐕𝐈𝐑𝐄𝐋 𝐕𝐈𝐃𝐄𝐎𝐒",     "desc": "Complete HD Access"},
]

HOW_TO_BUY_TEXT = (
    "📖 <b>How to Buy — पूरा तरीका</b>\n"
    "━━━━━━━━━━━━━━━\n\n"
    "1️⃣ नीचे दिए गए प्लान्स में से अपना पसंदीदा प्लान चुनें और टैप करें।\n\n"
    "2️⃣ प्लान खुलने पर <b>💳 Pay Now • Secure UPI</b> बटन पर टैप करें।\n\n"
    "3️⃣ QR कोड और UPI ID (<code>growthindia299@oksbi</code>) दिखेगी। किसी भी UPI ऐप से QR स्कैन करें या UPI ID पर पेमेंट करें।\n\n"
    "4️⃣ पेमेंट करने के बाद उसका <b>Screenshot</b> लें।\n\n"
    "5️⃣ बॉट पर वापस आकर <b>✅ Verify Payment</b> पर टैप करें और स्क्रीनशॉट भेजें।\n\n"
    "✅ एडमिन वेरिफाई करते ही आपको कंटेंट भेज दिया जाएगा!\n"
    "━━━━━━━━━━━━━━━"
)

# ========== Persistent DB Path ==========
DB_PATH = os.getenv("DB_PATH", "").strip()
if not DB_PATH:
    DB_PATH = "/data/users.db" if os.path.exists("/data") else "users.db"

_parent = os.path.dirname(DB_PATH)
if _parent:
    os.makedirs(_parent, exist_ok=True)

conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15.0)
_db_lock = threading.Lock()

with _db_lock:
    _c = conn.cursor()
    _c.execute("PRAGMA journal_mode=WAL")
    _c.execute("PRAGMA synchronous=NORMAL")
    _c.execute("PRAGMA busy_timeout=15000")
    _c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        first_name TEXT,
        username TEXT,
        started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    conn.commit()
    _c.close()


def db_query(query, params=()):
    with _db_lock:
        c = conn.cursor()
        try:
            c.execute(query, params)
            return c.fetchall()
        finally:
            c.close()


def db_execute(query, params=()):
    with _db_lock:
        c = conn.cursor()
        try:
            c.execute(query, params)
            conn.commit()
        finally:
            c.close()


# ========== In-memory State ==========
TRACKED_MSGS = {}
LAST_CB = {}
PENDING_PHOTO = {}
PENDING_NAME = {}
PENDING_AMOUNT = {}
PENDING_PKG = {}
PENDING_TS = {}


def track_msg(user_id, chat_id, msg_id):
    TRACKED_MSGS.setdefault(user_id, []).append((chat_id, msg_id, time.time()))


def generate_qr(amount: int) -> io.BytesIO:
    upi_link = f"upi://pay?pa={UPI_ID}&pn=GrowthIndia&am={amount}&cu=INR"
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(upi_link)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
