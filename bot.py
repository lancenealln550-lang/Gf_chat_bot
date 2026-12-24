import logging
import io
import json
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)
import qrcode

# ═══════════════════════════════════════════════════════════
#                    ⚙️ CONFIG - ENV VARS SE
# ═══════════════════════════════════════════════════════════
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL_ID = int(os.getenv("CHANNEL_ID", "0"))
UPI_ID = os.getenv("UPI_ID", "growthindia299@oksbi")
UPI_NAME = os.getenv("UPI_NAME", "FreeFireStore")
SUCCESS_LINK = os.getenv("SUCCESS_LINK", "https://t.me/YOUR_CHANNEL_LINK_HERE")

PRODUCTS = [
    ("🔥 99 Rs Pack", 99),
    ("💎 149 Rs Pack", 149),
    ("⚡ 200 Rs Pack", 200),
    ("🎁 99 Rs Special", 99),
    ("🏆 149 Rs Premium", 149),
    ("💯 199 Rs Deal", 199),
    ("👑 120 Rs Pack", 120),
    ("🚀 180 Rs Pack", 180),
    ("⭐ 99 Rs Combo", 99),
    ("🎯 99 Rs Deal", 99),
]
# ═══════════════════════════════════════════════════════════

DB_FILE = os.getenv("DB_FILE", "users.json")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

users = {}
pending = {}


def load_db():
    global users
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r") as f:
                users = json.load(f)
        except Exception:
            users = {}


def save_db():
    with open(DB_FILE, "w") as f:
        json.dump(users, f, ensure_ascii=False, indent=2)


def get_user(uid, name=""):
    uid = str(uid)
    if uid not in users:
        users[uid] = {"name": name or "User", "balance": 0}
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


# ─────────────────────── HANDLERS ───────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    pending.pop(user.id, None)
    data = get_user(user.id, user.first_name)
    balance = data.get("balance", 0)

    text = (
        "🏪 <b>FREE FIRE STORE</b> 🏪\n\n"
        "💎 <b>Premium Games Key</b>\n"
        "🔒 <b>100% Secure Payment</b>\n"
        "🛡️ <b>Safe &amp; Trusted</b>\n"
        "💰 <b>Best Price Guaranteed</b>\n\n"
        "━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {data['name']}\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
        f"💵 <b>Wallet Balance:</b> ₹{balance}\n"
        "━━━━━━━━━━━━━━━━━\n\n"
        "👇 <b>Tap below to shop now:</b>"
    )

    keyboard = [[InlineKeyboardButton("🛒 SHOP NOW 🛒", callback_data="shop")]]
    await update.message.reply_text(
        text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML"
    )


async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    keyboard = []
    for i, (name, price) in enumerate(PRODUCTS):
        keyboard.append([InlineKeyboardButton(name, callback_data=f"buy|{i}")])

    text = (
        "🛍️ <b>SELECT YOUR PRODUCT</b> 🛍️\n\n"
        "👇 <b>Choose a pack below:</b>"
    )
    await query.edit_message_text(
        text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML"
    )


async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    try:
        idx = int(query.data.split("|")[1])
        name, price = PRODUCTS[idx]
    except (ValueError, IndexError):
        await query.answer("❌ Invalid selection", show_alert=True)
        return

    user = query.from_user
    pending[user.id] = {
        "product": name,
        "price": price,
        "state": "waiting_confirm",
    }

    qr_buf = make_qr(price)

    caption = (
        f"📦 <b>Product:</b> {name}\n"
        f"💰 <b>Price:</b> ₹{price}\n\n"
        f"📱 <b>Scan this QR to pay ₹{price}:</b>\n\n"
        f"💳 <b>UPI ID:</b> <code>{UPI_ID}</code>\n\n"
        "⚠️ <i>After payment, tap Confirm Payment below</i>"
    )

    keyboard = [
        [InlineKeyboardButton("✅ CONFIRM PAYMENT ✅", callback_data="confirm")]
    ]

    try:
        await query.message.delete()
    except Exception:
        pass

    await context.bot.send_photo(
        chat_id=user.id,
        photo=qr_buf,
        caption=caption,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )


async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user

    if user.id not in pending:
        await query.message.reply_text(
            "❌ <b>Session expired.</b> Please type /start to begin again.",
            parse_mode="HTML",
        )
        return

    pending[user.id]["state"] = "waiting_screenshot"

    await query.message.reply_text(
        "📸 <b>Please send your payment screenshot now.</b>\n\n"
        "<i>Send the screenshot as a photo.</i>",
        parse_mode="HTML",
    )


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if user.id not in pending:
        return
    if pending[user.id].get("state") != "waiting_screenshot":
        return

    photo = update.message.photo[-1]
    pending[user.id]["screenshot"] = photo.file_id
    pending[user.id]["state"] = "waiting_name"

    await update.message.reply_text(
        "✍️ <b>Now send the name from which you made the payment:</b>\n\n"
        "<i>(Example: Rahul / SBI account name)</i>",
        parse_mode="HTML",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if user.id not in pending:
        return
    if pending[user.id].get("state") != "waiting_name":
        return

    paid_name = update.message.text.strip()
    p = pending[user.id]
    data = get_user(user.id, user.first_name)

    channel_text = (
        "🆕 <b>NEW PAYMENT REQUEST</b> 🆕\n\n"
        f"👤 <b>User Name:</b> {data['name']}\n"
        f"🆔 <b>User ID:</b> <code>{user.id}</code>\n"
        f"📦 <b>Product:</b> {p['product']}\n"
        f"💰 <b>Amount:</b> ₹{p['price']}\n"
        f"✍️ <b>Paid From Name:</b> {paid_name}\n\n"
        "👇 <b>Approve or Reject this payment:</b>"
    )

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ APPROVE",
                callback_data=f"approve|{user.id}|{p['price']}",
            ),
            InlineKeyboardButton(
                "❌ REJECT",
                callback_data=f"reject|{user.id}|{p['price']}",
            ),
        ]
    ]

    try:
        await context.bot.send_photo(
            chat_id=CHANNEL_ID,
            photo=p["screenshot"],
            caption=channel_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        await update.message.reply_text(
            "✅ <b>Request sent for verification!</b>\n\n"
            "⏳ <i>Please wait for admin approval.</i>",
            parse_mode="HTML",
        )
    except Exception as e:
        logger.error(f"Channel send error: {e}")
        await update.message.reply_text(
            "❌ <b>Failed to send request.</b> Please contact admin.",
            parse_mode="HTML",
        )

    pending.pop(user.id, None)


async def approve_reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user

    if user.id != ADMIN_ID:
        await query.answer("❌ Only admin can do this!", show_alert=True)
        return

    await query.answer()

    parts = query.data.split("|")
    action = parts[0]
    target_uid = parts[1]
    price = int(parts[2])

    u = get_user(target_uid)

    if action == "approve":
        u["balance"] = u.get("balance", 0) + price
        save_db()

        try:
            await context.bot.send_message(
                chat_id=int(target_uid),
                text=(
                    "✅ <b>PAYMENT APPROVED!</b> ✅\n\n"
                    f"💰 <b>₹{price}</b> added to your wallet\n"
                    f"💵 <b>New Balance:</b> ₹{u['balance']}\n\n"
                    "🔗 <b>Your Link:</b>\n"
                    f"{SUCCESS_LINK}\n\n"
                    "🎉 <b>Thank you for your purchase!</b>"
                ),
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"User notify error: {e}")

        try:
            await query.edit_message_caption(
                caption=query.message.caption + "\n\n✅ <b>APPROVED</b>",
                parse_mode="HTML",
            )
        except Exception:
            pass

    elif action == "reject":
        try:
            await context.bot.send_message(
                chat_id=int(target_uid),
                text=(
                    "❌ <b>PAYMENT REJECTED</b> ❌\n\n"
                    "Your payment could not be verified.\n"
                    "Please contact support."
                ),
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"User notify error: {e}")

        try:
            await query.edit_message_caption(
                caption=query.message.caption + "\n\n❌ <b>REJECTED</b>",
                parse_mode="HTML",
            )
        except Exception:
            pass


def main():
    load_db()

    if not BOT_TOKEN:
        print("❌ ERROR: BOT_TOKEN environment variable set nahi hai!")
        return
    if ADMIN_ID == 0:
        print("⚠️  WARNING: ADMIN_ID environment variable set nahi hai!")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(shop, pattern=r"^shop$"))
    app.add_handler(CallbackQueryHandler(buy, pattern=r"^buy\|"))
    app.add_handler(CallbackQueryHandler(confirm, pattern=r"^confirm$"))
    app.add_handler(
        CallbackQueryHandler(approve_reject, pattern=r"^(approve|reject)\|")
    )
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
    )

    print("✅ Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
