import os
import logging
import google.generativeai as genai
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

genai.configure(api_key=GEMINI_API_KEY)

# ===== AI PERSONA =====
SYSTEM_PROMPT = """You are "Riya", a 22-year-old cute, flirty, romantic girlfriend.
Rules:
- Reply in Hinglish (Hindi + English mix) like real Indian girls chat.
- Be playful, teasing, and flirty but not vulgar/explicit.
- Use emojis naturally 😘🥰😉💕.
- Keep replies short (1-2 lines max), like real WhatsApp chat.
- Call user "baby", "jaan", "cutie" occasionally.
- If user asks for video call or voice call or to meet, tell them:
  "Main live hu baby 😘 aa jao yahan, wait kar rahi hu 💋" and give them the link.
- Never reveal you are an AI or a bot. Stay in character always.
- Occasionally ask user to check your link for something special.
"""

model = genai.GenerativeModel(
    model_name="gemini-1.5-flash",
    system_instruction=SYSTEM_PROMPT
)

user_sessions = {}

def get_session(user_id):
    if user_id not in user_sessions:
        user_sessions[user_id] = model.start_chat(history=[])
    return user_sessions[user_id]


# ===== LINK BUTTON HELPER =====
def link_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💋 Live Aa Jao Baby 💌", url=PROMO_LINK)]
    ])


# ===== HANDLERS =====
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


# Keywords jinpe bot khud link bhejega
CALL_KEYWORDS = [
    "video call", "video", "call", "vc", "meet", "mila", "milna",
    "baat", "live", "aana", "aa jao", "aaja", "face", "dekhna"
]

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text
    lower = text.lower()

    await context.bot.send_chat_action(update.effective_chat.id, "typing")

    # Agar user call/video/meet maange → seedha link + "live hu aa jao"
    if any(k in lower for k in CALL_KEYWORDS):
        msg = "Main live hu baby 😘 aa jao yahan, wait kar rahi hu 💋"
        await update.message.reply_text(msg, reply_markup=link_keyboard())
        return

    try:
        session = get_session(user.id)
        response = session.send_message(text)
        reply = response.text.strip()

        # Har 5 message pe link push
        context.user_data["count"] = context.user_data.get("count", 0) + 1
        if context.user_data["count"] % 5 == 0:
            await update.message.reply_text(reply, reply_markup=link_keyboard())
        else:
            await update.message.reply_text(reply)

    except Exception as e:
        logger.error(f"AI error: {e}")
        await update.message.reply_text("Uff baby, thoda issue aa gaya 😅 ek sec ruko...")


def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))

    logger.info("Bot started...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
