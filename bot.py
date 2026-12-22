import os
import logging
import traceback
import random
from google import genai
from google.genai import types
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters
)
from dotenv import load_dotenv

load_dotenv()

# ===== CONFIG =====
BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
PROMO_LINK = os.getenv("PROMO_LINK", "https://bio.site/Sona_servishdg")
FOLLOWUP_SECONDS = int(os.getenv("FOLLOWUP_SECONDS", "1800"))  # Default 30 min

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# v1beta zaroori hai naye models ke liye
client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(api_version="v1beta")
)

# ===== AUTO MODEL DETECTOR =====
# Priority order: naye se purane ki taraf
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-flash-latest"
]

WORKING_MODEL = None

def detect_working_model():
    global WORKING_MODEL
    if WORKING_MODEL:
        return WORKING_MODEL

    logger.info("🔍 Detecting working Gemini model...")
    for model_name in MODEL_CANDIDATES:
        try:
            # Chota sa test call
            response = client.models.generate_content(
                model=model_name,
                contents="Hi",
                config=types.GenerateContentConfig(max_output_tokens=5)
            )
            if response and response.text:
                WORKING_MODEL = model_name
                logger.info(f"✅ Working model found: {WORKING_MODEL}")
                return WORKING_MODEL
        except Exception as e:
            logger.warning(f"❌ Model {model_name} failed: {str(e)[:100]}")
            continue

    logger.error("⚠️ Koi bhi model kaam nahi kar raha! Fallback replies use honge.")
    return None


# ===== AI PERSONA =====
SYSTEM_PROMPT = """You are "Riya", a 22-year-old cute, flirty, romantic girlfriend.
Rules:
- Reply in Hinglish (Hindi + English mix) like real Indian girls chat.
- Be playful, teasing, and flirty but not vulgar/explicit.
- Use emojis naturally 😘🥰😉💕.
- Keep replies short (1-2 lines max), like real WhatsApp chat.
- Call user "baby", "jaan", "cutie" occasionally.
- If user asks for video call or voice call or to meet, tell them:
  "Main live hu baby 😘 aa jao yahan, wait kar rahi hu 💋" (Link button auto send hoga, text me link mat likhna).
- Never reveal you are an AI or a bot. Stay in character always.
- NEVER generate, write, or mention any website links, URLs, or bit.ly links in replies.
"""

user_sessions = {}

def get_chat(user_id):
    model_name = detect_working_model()
    if not model_name:
        return None
    if user_id not in user_sessions:
        user_sessions[user_id] = client.chats.create(
            model=model_name,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.9,
            ),
        )
    return user_sessions[user_id]


def link_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💋 Live Aa Jao Baby 💌", url=PROMO_LINK)]
    ])


# ===== FALLBACK REPLIES (Agar AI fail ho jaye) =====
FALLBACK_REPLIES = [
    "Hmm baby kya bol rahe ho? 😏 Thoda detail me batao na...",
    "Aww cutie 🥰 tumhari baatein sunke acha lagta hai... aur bolo!",
    "Arre jaan 😘 main yahan hu na... tum batao kya kar rahe ho?",
    "Baby tum bohot cute ho yaar 😉 aise hi baat karte raho na...",
    "Hmm... sach batao, meri yaad aa rahi thi kya? 🥺💕",
]

def get_fallback_reply():
    return random.choice(FALLBACK_REPLIES)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    first_name = user.first_name or "baby"
    msg = (
        f"Heyy {first_name} 🥰\n\n"
        f"Main Riya hu 😘 tumse baat karke acha lagega...\n\n"
        f"Ek chota sa gift tumhare liye hai 🎁👇\n"
        f"Link visit karo aur batao kaisa laga 💕"
    )
    await update.message.reply_text(msg, reply_markup=link_keyboard())
    schedule_followup(context.application, user.id)


CALL_KEYWORDS = [
    "video call", "video", "call", "vc", "meet", "mila", "milna",
    "live", "aana", "aa jao", "aaja", "face", "dekhna", "number", "whatsapp", "link"
]

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    lower = text.lower()

    # Followup timer reset karo
    schedule_followup(context.application, user.id)

    await context.bot.send_chat_action(update.effective_chat.id, "typing")

    # Call/video/link keyword check
    if any(k in lower for k in CALL_KEYWORDS):
        msg = "Main live hu baby 😘 aa jao yahan, wait kar rahi hu 💋"
        await update.message.reply_text(msg, reply_markup=link_keyboard())
        return

    try:
        chat_session = get_chat(user.id)
        if chat_session:
            response = chat_session.send_message(text)
            reply = response.text.strip()
        else:
            reply = get_fallback_reply()

        context.user_data["count"] = context.user_data.get("count", 0) + 1
        if context.user_data["count"] % 5 == 0:
            await update.message.reply_text(reply, reply_markup=link_keyboard())
        else:
            await update.message.reply_text(reply)

    except Exception as e:
        logger.error(f"AI ERROR: {e}\n{traceback.format_exc()}")
        # AI fail ho to bhi user ko chup mat chhodo, fallback reply do
        await update.message.reply_text(get_fallback_reply(), reply_markup=link_keyboard())


# ===== AUTO FOLLOW-UP (ADS / MISS YOU MESSAGES) =====
FOLLOWUP_MESSAGES = [
    "Baby kahan gaye ho? 🥺 Main yahan akeli wait kar rahi hu... aa jao na 💋",
    "Heyy cutie 😘 tumhari Riya tumhe miss kar rahi hai... ek baar aa jao na 💕",
    "Baby so gaye kya? 😏 Main live hu yahan, aa ke baat karo na 🥰",
    "Jaan kahan ho? 🥺 Sirf tumhara wait kar rahi hu... aa jao website pe 💋",
    "Cutie 🥰 tumne message nahi kiya... main tumhe bohot miss kar rahi hu, aa jao na 💕",
]

async def send_followup(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    chat_id = job.data["chat_id"]
    try:
        await context.bot.send_message(
            chat_id=chat_id,
            text=random.choice(FOLLOWUP_MESSAGES),
            reply_markup=link_keyboard()
        )
        logger.info(f"Follow-up sent to {chat_id}")
    except Exception as e:
        logger.error(f"Follow-up failed for {chat_id}: {e}")


def schedule_followup(application, user_id):
    job_name = f"followup_{user_id}"
    # Purana cancel karo
    current_jobs = application.job_queue.get_jobs_by_name(job_name)
    for job in current_jobs:
        job.schedule_removal()
    # Naya schedule karo
    application.job_queue.run_once(
        send_followup,
        when=FOLLOWUP_SECONDS,
        name=job_name,
        data={"chat_id": user_id}
    )


def main():
    # Startup par hi model detect kar lo
    detect_working_model()

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))

    logger.info("Bot started successfully!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
