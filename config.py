import os
import io
import time
import threading
import sqlite3
import qrcode
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
UPI_ID = os.getenv("UPI_ID", "BHARATPE2G0D0I8G5N41361@unitype")

# ========== IDs ==========
CHANNEL_ID = -1005798692089        # Approve/Reject channel
PROOF_CHANNEL_ID = -1003482012570  # Proof channel (sirf "Abhi Kharide" button)
ADMIN_ID = 9028552389

# ========== Links ==========
PROOF_LINK = "https://t.me/+TZJyqcvIOtdmMDM1"
DELIVERY_LINK = "https://t.me/+Zw9iPW51AMNkNWU1"
BOT_START_LINK = "https://t.me/Dark_desi_bot?start=475211933"

IMG1_URL = "https://raw.githubusercontent.com/growthindia299-cell/pom_bot/main/images/image1.jpg"
IMG2_URL = "https://raw.githubusercontent.com/growthindia299-cell/pom_bot/main/images/image2.jpeg"

# ========== SQLite with WAL + lock (safe for heavy traffic) ==========
conn = sqlite3.connect(
    "users.db",
    check_same_thread=False,
    timeout=10.0,
)
_db_lock = threading.Lock()

with _db_lock:
    _c = conn.cursor()
    _c.execute("PRAGMA journal_mode=WAL")
    _c.execute("PRAGMA synchronous=NORMAL")
    _c.execute("PRAGMA busy_timeout=10000")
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
    """Thread-safe read"""
    with _db_lock:
        c = conn.cursor()
        try:
            c.execute(query, params)
            return c.fetchall()
        finally:
            c.close()


def db_execute(query, params=()):
    """Thread-safe write"""
    with _db_lock:
        c = conn.cursor()
        try:
            c.execute(query, params)
            conn.commit()
        finally:
            c.close()


# ========== Plans ==========
PLANS = [
    {"price": 79,  "name": "𝐈𝐍𝐃𝐈𝐀𝐍 𝐃𝐄𝐒𝐈 𝐕𝐈𝐋𝐋𝐀𝐆𝐄 𝐆𝐈𝐑𝐋",           "desc": "Full Collection Access"},
    {"price": 169,  "name": "𝐁𝐇𝐀𝐈 𝐁𝐄𝐇𝐄𝐍 𝐌𝐎𝐌 𝐒𝐔𝐍 𝐕𝐈𝐃𝐄𝐎𝐒 𝐏𝐀𝐂𝐊𝐀𝐆𝐄",  "desc": "Single Video Collection"},
    {"price": 179, "name": "𝐑@𝐏𝐄 𝐂𝐎𝐋𝐋𝐄𝐂𝐓𝐈𝐎𝐍",                      "desc": "Premium Pack Access"},
    {"price": 149, "name": "𝐇𝐈𝐃𝐃𝐄𝐍 𝐒𝐏𝐘 𝐂𝐀𝐌𝐄𝐑𝐀",                    "desc": "VIP Collection Access"},
    {"price": 140, "name": "𝐀𝐋𝐋 𝐕𝐈𝐃𝐄𝐎𝐒 𝐀𝐊 𝐒𝐀𝐓𝐇",                   "desc": "All Videos Full Access"},
    {"price": 177,  "name": "𝐀𝐋𝐋 𝐕𝐈𝐑𝐄𝐋 𝐕𝐈𝐃𝐄𝐎𝐒",                     "desc": "Trending Videos Access"},
    {"price": 159, "name": "€𝐇𝐈𝐋𝐃 𝐕𝐈𝐃𝐄𝐎𝐒 𝐏𝐀𝐂𝐊𝐀𝐆𝐄",                "desc": "Exclusive Hits Access"},
    {"price": 208, "name": "𝐈𝐍𝐒𝐓𝐀𝐆𝐑𝐀𝐌 𝐈𝐍𝐃𝐈𝐀𝐍 𝐕𝐈𝐑𝐄𝐋 𝐕𝐈𝐃𝐄𝐎𝐒",     "desc": "Complete HD Access"},
]

# ========== How to Buy ==========
HOW_TO_BUY_TEXT = (
    "📖 <b>How to Buy — पूरा तरीका</b>\n"
    "━━━━━━━━━━━━━━━\n\n"
    "1️⃣ नीचे दिए गए प्लान्स में से अपना पसंदीदा प्लान चुनें और टैप करें।\n\n"
    "2️⃣ प्लान खुलने पर <b>💳 Pay Now • Secure UPI</b> बटन पर टैप करें।\n\n"
    "3️⃣ QR कोड और UPI ID (<code>growthindia299@oksbi</code>) दिखेगी। किसी भी UPI ऐप (GPay, PhonePe, Paytm) से QR स्कैन करें या UPI ID पर पेमेंट करें। राशि अपने आप भर जाएगी।\n\n"
    "4️⃣ पेमेंट करने के बाद उसका <b>Screenshot</b> लें। ध्यान रखें कि Transaction ID साफ दिख रही हो।\n\n"
    "5️⃣ बॉट पर वापस आकर <b>✅ Verify Payment</b> पर टैप करें और स्क्रीनशॉट भेजें।\n\n"
    "✅ एडमिन वेरिफाई करते ही आपको तुरंत ID/लिंक मिल जाएगा!\n"
    "━━━━━━━━━━━━━━━"
)

# ========== In-memory state ==========
# TRACKED_MSGS: {user_id: [(chat_id, msg_id, timestamp), ...]}
TRACKED_MSGS = {}
LAST_CB = {}            # {user_id: (data, timestamp)}
PENDING_PHOTO = {}
PENDING_NAME = {}
PENDING_AMOUNT = {}
PENDING_PKG = {}


def track_msg(user_id, chat_id, msg_id):
    TRACKED_MSGS.setdefault(user_id, []).append((chat_id, msg_id, time.time()))


# ========== Dynamic QR generator ==========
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
