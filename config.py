import os
import io
import sqlite3
import qrcode
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
UPI_ID = os.getenv("UPI_ID", "BHARATPE2G0D0I8G5N41361@unitype")
CHANNEL_ID = int(os.getenv("CHANNEL_ID", "-1005798692089"))
ADMIN_ID = int(os.getenv("ADMIN_ID", "9028552389"))

# यहाँ अपना प्रूफ चैनल लिंक और डिलीवरी लिंक बदलो
PROOF_LINK = "https://t.me/+TZJyqcvIOtdmMDM1"
DELIVERY_LINK = "https://t.me/+Zw9iPW51AMNkNWU1"

IMG1_URL = "https://raw.githubusercontent.com/growthindia299-cell/pom_bot/main/images/image1.jpg"
IMG2_URL = "https://raw.githubusercontent.com/growthindia299-cell/pom_bot/main/images/image2.jpeg"

# ========== डेटाबेस ==========
conn = sqlite3.connect("users.db", check_same_thread=False)
cur = conn.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    first_name TEXT,
    username TEXT,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
conn.commit()

# ==========================================================
# ⚠️ पैकेज का नाम और कीमत यहाँ बदलो (बटन अपने आप बदल जाएंगे)
# ==========================================================
PLANS = [
    {"price": 79,  "name": "𝐈𝐍𝐃𝐈𝐀𝐍 𝐃𝐄𝐒𝐈 𝐕𝐈𝐋𝐋𝐀𝐆𝐄 𝐆𝐈𝐑𝐋",   "desc": "Full Collection Access"},
    {"price": 169,  "name": "𝐁𝐇𝐀𝐈 𝐁𝐄𝐇𝐄𝐍 𝐌𝐎𝐌 𝐒𝐔𝐍 𝐕𝐈𝐃𝐄𝐎𝐒 𝐏𝐀𝐂𝐊𝐀𝐆𝐄",  "desc": "Single Video Collection"},
    {"price": 179, "name": "𝐑@𝐏𝐄 𝐂𝐎𝐋𝐋𝐄𝐂𝐓𝐈𝐎𝐍",   "desc": "Premium Pack Access"},
    {"price": 149, "name": "𝐇𝐈𝐃𝐃𝐄𝐍 𝐒𝐏𝐘 𝐂𝐀𝐌𝐄𝐑𝐀",  "desc": "VIP Collection Access"},
    {"price": 300, "name": "𝐀𝐋𝐋 𝐕𝐈𝐃𝐄𝐎𝐒 𝐀𝐊 𝐒𝐀𝐓𝐇 ",   "desc": "All Videos Full Access"},
    {"price": 98,  "name": "𝐀𝐋𝐋 𝐕𝐈𝐑𝐄𝐋 𝐕𝐈𝐃𝐄𝐎𝐒", "desc": "Trending Videos Access"},
    {"price": 149, "name": "€𝐇𝐈𝐋𝐃 𝐕𝐈𝐃𝐄𝐎𝐒 𝐏𝐀𝐂𝐊𝐀𝐆𝐄",    "desc": "Exclusive Hits Access"},
    {"price": 208, "name": "𝐈𝐍𝐒𝐓𝐀𝐆𝐑𝐀𝐌 𝐈𝐍𝐃𝐈𝐀𝐍 𝐕𝐈𝐑𝐄𝐋 𝐕𝐈𝐃𝐄𝐎𝐒",   "desc": "Complete HD Access"},
]

# ========== How to Buy (एक ही बार में पूरा गाइड) ==========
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

# ========== ट्रैकिंग / 8 मिनट ऑटो-डिलीट ==========
LAST_CB = {}
TRACKED_MSGS = {}
PENDING_PHOTO = {}
PENDING_NAME = {}
PENDING_AMOUNT = {}
PENDING_PKG = {}

def track_msg(user_id, chat_id, msg_id):
    TRACKED_MSGS.setdefault(user_id, []).append((chat_id, msg_id))

def reset_cleanup(job_queue, user_id):
    for j in job_queue.get_jobs_by_name(f"clean_{user_id}"):
        j.schedule_removal()
    job_queue.run_once(cleanup_job, when=480, data=user_id, name=f"clean_{user_id}")

async def cleanup_job(context):
    user_id = context.job.data
    msgs = TRACKED_MSGS.pop(user_id, [])
    for chat_id, msg_id in msgs:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except Exception:
            pass

# ========== डायनामिक QR जनरेटर ==========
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
