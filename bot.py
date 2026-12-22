import os
import logging
import traceback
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

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# v1beta API version zaroori hai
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
  "Main live hu baby 😘 aa jao yahan, wait kar rahi hu 💋" (The link button will be sent automatically by the system, DO NOT write any link in text).
- Never reveal you are an AI or a bot. Stay in character always.
- NEVER generate, write, or mention any website links, URLs, or bit.ly links in your replies. Do not create fake links under any circumstances.
"""

user_sessions = {}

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
    msg = (
        f"Heyy {first_name} 🥰\n\n"
        f"Main Riya hu 😘 tumse baat karke acha lagega...\n\n"
        f"Ek chota sa gift tumhare liye hai 🎁👇\n"
        f"Link visit karo aur batao kaisa laga 💕"
    )
    await update.message.reply_text(msg, reply_markup=link_keyboard())


# Keywords jinpe seedha link bhejna hai
CALL_KEYWORDS = [
    "video call", "video", "call", "vc", "meet", "mila", "milna",
    "live", "aana", "aa jao", "aaja", "face", "dekhna", "number", "whatsapp"
]

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    lower = text.lower()

    await context.bot.send_chat_action(update.effective_chat.id, "typing")

    # Agar user call/video/meet maange ya link maange
    if any(k in lower for k in CALL_KEYWORDS):
        msg = "Main live hu baby 😘 aa jao yahan, wait kar rahi hu 💋"
        await update.message.reply_text(msg, reply_markup=link_keyboard())
        return

    try:
        chat_session = get_chat(user.id)
        response = chat_session.send_message(text)
        reply = response.text.strip()

        # Har 5 message pe link button push
        context.user_data["count"] = context.user_data.get("count", 0) + 1
        if context.user_data["count"] % 5 == 0:
            await update.message.reply_text(reply, reply_markup=link_keyboard())
        else:
            await update.message.reply_text(reply)

    except Exception as e:
        logger.error(f"AI ERROR: {e}\n{traceback.format_exc()}")
        await update.message.reply_text("Uff baby, thoda issue aa gaya 😅 ek sec ruko...")


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))

    logger.info("Bot started successfully!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
