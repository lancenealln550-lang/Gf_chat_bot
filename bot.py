import os
import logging
import traceback
from google import genai
from google.genai import types
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters, JobQueue
)
from dotenv import load_dotenv

load_dotenv()

# ===== CONFIG =====
BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
PROMO_LINK = os.getenv("PROMO_LINK", "https://bio.site/Sona_servishdg")

# Follow-up time (seconds) - default 30 minutes (1800 sec)
# 1 hour = 3600, 2 hour = 7200, 50 min = 3000, 3 min = 180
FOLLOWUP_SECONDS = int(os.getenv("FOLLOWUP_SECONDS", "1800"))

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(api_version="v1beta")
)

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

# Follow-up ke liye saved users
active_users = set()


def get_chat(user_id):
    if user_id not in user_sessions:
        user_sessions[user_id] = client.chats.create(
            model="gemini-3.5-flash-lite",
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
            ),
        )
    return user_sessions[user_id]


def link_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💋 Live Aa Jao Baby 💌", url=PROMO_LINK)]
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    first_name = user.first_name or "baby"

    active_users.add(user.id)

    msg = (
        f"Heyy {first_name} 🥰\n\n"
        f"Main Riya hu 😘 tumse baat karke acha lagega...\n\n"
        f"Ek chota sa gift tumhare liye hai 🎁👇\n"
        f"Link visit karo aur batao kaisa laga 💕"
    )
    await update.message.reply_text(msg, reply_markup=link_keyboard())

    # Follow-up job start/reset
    schedule_followup(context.application, user.id, user.first_name or "baby", context.chat_data)


CALL_KEYWORDS = [
    "video call", "video", "call", "vc", "meet", "mila", "milna",
    "live", "aana", "aa jao", "aaja", "face", "dekhna", "number", "whatsapp"
]

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    lower = text.lower()

    active_users.add(user.id)

    # User ne message kiya to purana follow-up cancel karo
    schedule_followup(context.application, user.id, user.first_name or "baby", context.chat_data)

    await context.bot.send_chat_action(update.effective_chat.id, "typing")

    if any(k in lower for k in CALL_KEYWORDS):
        msg = "Main live hu baby 😘 aa jao yahan, wait kar rahi hu 💋"
        await update.message.reply_text(msg, reply_markup=link_keyboard())
        return

    try:
        chat_session = get_chat(user.id)
        response = chat_session.send_message(text)
        reply = response.text.strip()

        context.user_data["count"] = context.user_data.get("count", 0) + 1
        if context.user_data["count"] % 5 == 0:
            await update.message.reply_text(reply, reply_markup=link_keyboard())
        else:
            await update.message.reply_text(reply)

    except Exception as e:
        logger.error(f"AI ERROR: {e}\n{traceback.format_exc()}")
        await update.message.reply_text("Uff baby, thoda issue aa gaya 😅 ek sec ruko...")


# ===== AUTO FOLLOW-UP =====
FOLLOWUP_MESSAGES = [
    "Baby kahan gaye ho? 🥺 Main yahan akeli wait kar rahi hu... aa jao na 💋",
    "Heyy cutie 😘 tumhari Riya tumhe miss kar rahi hai... ek baar aa jao na 💕",
    "Baby so gaye kya? 😏 Main live hu yahan, aa ke baat karo na 🥰",
    "Jaan kahan ho? 🥺 Sirf tumhara wait kar rahi hu... aa jao website pe 💋",
    "Cutie 🥰 tumne message nahi kiya... main tumhe bohot miss kar rahi hu, aa jao na 💕",
]

async def send_followup(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    user_id = job.data["user_id"]
    first_name = job.data["first_name"]
    chat_id = job.data["chat_id"]

    # Random message pick
    import random
    base_msg = random.choice(FOLLOWUP_MESSAGES)

    try:
        await context.bot.send_message(
            chat_id=chat_id,
            text=base_msg,
            reply_markup=link_keyboard()
        )
        logger.info(f"Follow-up sent to {user_id}")
    except Exception as e:
        logger.error(f"Follow-up failed for {user_id}: {e}")


def schedule_followup(application, user_id, first_name, chat_data):
    """Purana job cancel karo aur naya schedule karo"""
    job_name = f"followup_{user_id}"

    # Purana job hatao
    current_jobs = application.job_queue.get_jobs_by_name(job_name)
    for job in current_jobs:
        job.schedule_removal()

    # Naya job schedule karo
    application.job_queue.run_once(
        send_followup,
        when=FOLLOWUP_SECONDS,
        name=job_name,
        data={
            "user_id": user_id,
            "first_name": first_name,
            "chat_id": user_id  # private chat me user_id hi chat_id hota hai
        }
    )
    logger.info(f"Follow-up scheduled for {user_id} in {FOLLOWUP_SECONDS}s")


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))

    logger.info("Bot started successfully!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
