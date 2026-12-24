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

# ⏰ Auto reminder interval (minutes)
REMINDER_INTERVAL = int(os.getenv("REMINDER_INTERVAL", "5"))

# 🎮 PRODUCTS with DEMO VIDEO LINK
PRODUCTS = [
    ("🔥 99 Rs Pack", 99, "https://youtu.be/VIDEO_LINK_1"),
    ("💎 149 Rs Pack", 149, "https://youtu.be/VIDEO_LINK_2"),
    ("⚡ 200 Rs Pack", 200, "https://youtu.be/VIDEO_LINK_3"),
    ("🎁 99 Rs Special", 99, "https://youtu.be/VIDEO_LINK_4"),
    ("🏆 149 Rs Premium", 149, "https://youtu.be/VIDEO_LINK_5"),
    ("💯 199 Rs Deal", 199, "https://youtu.be/VIDEO_LINK_6"),
    ("👑 120 Rs Pack", 120, "https://youtu.be/VIDEO_LINK_7"),
    ("🚀 180 Rs Pack", 180, "https://youtu.be/VIDEO_LINK_8"),
    ("⭐ 99 Rs Combo", 99, "https://youtu.be/VIDEO_LINK_9"),
    ("🎯 99 Rs Deal", 99, "https://youtu.be/VIDEO_LINK_10"),
]
# ═══════════════════════════════════════════════════════════

DB_FILE = os.getenv("DB_FILE", "users.json")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

users = {}
pending = {}
bot_active = {}  # user_id -> True/False (kya user ne start kiya hai)


def load_db():
    global users, bot_active
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r") as f:
                data = json.load(f)
                users = data.get("users", {})
                bot_active = data.get("bot_active", {})
        except Exception:
            users = {}
            bot_active = {}


def save_db():
    with open(DB_FILE, "w") as f:
        json.dump({"users": users, "bot_active": bot_active}, f,
                  ensure_ascii=False, indent=2)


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


# ─────────────────────── KEYBOARDS ───────────────────────

def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🛒 SHOP NOW 🛒", callback_data="shop")],
        [InlineKeyboardButton("🏠 HOME", callback_data="home")],
    ])


def shop_keyboard():
    keyboard = []
    for i, (name, price, _) in enumerate(PRODUCTS):
        keyboard.append([InlineKeyboardButton(name, callback_data=f"buy|{i}")])
    keyboard.append([InlineKeyboardButton("🔙 BACK TO HOME", callback_data="home")])
    return InlineKeyboardMarkup(keyboard)


def product_keyboard(idx):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 WATCH DEMO VIDEO", callback_data=f"demo|{idx}")],
        [InlineKeyboardButton("✅ CONFIRM PAYMENT ✅", callback_data="confirm")],
        [InlineKeyboardButton("🔙 BACK TO SHOP", callback_data="shop")],
    ])


def back_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 BACK TO SHOP", callback_data="shop")],
        [InlineKeyboardButton("🏠 HOME", callback_data="home")],
    ])


# ─────────────────────── HANDLERS ───────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    pending.pop(user.id, None)
    bot_active[str(user.id)] = True
    save_db()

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
        "✅ <b>Bot is now active for you!</b>\n"
        "👇 <b>Tap below to shop now:</b>"
    )

    await update.message.reply_text(
        text, reply_markup=main_menu_keyboard(), parse_mode="HTML"
    )


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    bot_active[str(user.id)] = False
    save_db()
    await update.message.reply_text(
        "🔴 <b>Bot stopped for you.</b>\n\n"
        "Aapko ab reminders nahi milenge.\n"
        "Wapas start karne ke liye /start bhejein.",
        parse_mode="HTML",
    )


async def home(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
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

    try:
        await query.edit_message_text(
            text, reply_markup=main_menu_keyboard(), parse_mode="HTML"
        )
    except Exception:
        await context.bot.send_message(
            chat_id=user.id, text=text,
            reply_markup=main_menu_keyboard(), parse_mode="HTML"
        )


async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    text = (
        "🛍️ <b>SELECT YOUR PRODUCT</b> 🛍️\n\n"
        "👇 <b>Choose a pack below:</b>\n"
        "🎬 <i>Har product ke saath demo video bhi available hai</i>"
    )
    try:
        await query.edit_message_text(
            text, reply_markup=shop_keyboard(), parse_mode="HTML"
        )
    except Exception:
        await context.bot.send_message(
            chat_id=query.from_user.id, text=text,
            reply_markup=shop_keyboard(), parse_mode="HTML"
        )


async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    try:
        idx = int(query.data.split("|")[1])
        name, price, video = PRODUCTS[idx]
    except (ValueError, IndexError):
        await query.answer("❌ Invalid selection", show_alert=True)
        return

    user = query.from_user
    pending[user.id] = {
        "product": name,
        "price": price,
        "index": idx,
        "state": "waiting_confirm",
    }

    qr_buf = make_qr(price)

    caption = (
        f"📦 <b>Product:</b> {name}\n"
        f"💰 <b>Price:</b> ₹{price}\n\n"
        f"📱 <b>Scan this QR to pay ₹{price}:</b>\n\n"
        f"💳 <b>UPI ID:</b> <code>{UPI_ID}</code>\n\n"
        "⚠️ <i>Payment ke baad niche CONFIRM PAYMENT dabayein</i>\n"
        "🎬 <i>Pehle demo video dekhna chahte hain? Niche button dabayein</i>"
    )

    try:
        await query.message.delete()
    except Exception:
        pass

    await context.bot.send_photo(
        chat_id=user.id,
        photo=qr_buf,
        caption=caption,
        reply_markup=product_keyboard(idx),
        parse_mode="HTML",
    )


async def demo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    try:
        idx = int(query.data.split("|")[1])
        name, price, video = PRODUCTS[idx]
    except (ValueError, IndexError):
        await query.answer("❌ Invalid video", show_alert=True)
        return

    text = (
        f"🎬 <b>DEMO VIDEO</b> 🎬\n\n"
        f"📦 <b>Product:</b> {name}\n"
        f"💰 <b>Price:</b> ₹{price}\n\n"
        f"🔗 <b>Video Link:</b>\n{video}\n\n"
        "👆 <i>Video dekhne ke liye link par click karein</i>"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 OPEN VIDEO", url=video)],
        [InlineKeyboardButton("🔙 BACK TO PRODUCT", callback_data=f"buy|{idx}")],
        [InlineKeyboardButton("🛒 BACK TO SHOP", callback_data="shop")],
    ])

    await query.message.reply_text(
        text, reply_markup=keyboard, parse_mode="HTML",
        disable_web_page_preview=True
    )


async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user

    if user.id not in pending:
        await query.message.reply_text(
            "❌ <b>Session expired.</b> Please /start again.",
            reply_markup=back_keyboard(),
            parse_mode="HTML",
        )
        return

    pending[user.id]["state"] = "waiting_screenshot"

    await query.message.reply_text(
        "📸 <b>Please send your payment screenshot now.</b>\n\n"
        "<i>Send the screenshot as a photo.</i>",
        reply_markup=back_keyboard(),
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
        reply_markup=back_keyboard(),
        parse_mode="HTML",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text_in = update.message.text.strip()

    if user.id not in pending:
        await start(update, context)
        return

    state = pending[user.id].get("state")

    if state == "waiting_name":
        paid_name = text_in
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

        keyboard = InlineKeyboardMarkup([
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
        ])

        try:
            await context.bot.send_photo(
                chat_id=CHANNEL_ID,
                photo=p["screenshot"],
                caption=channel_text,
                reply_markup=keyboard,
                parse_mode="HTML",
            )
            await update.message.reply_text(
                "✅ <b>Request sent for verification!</b>\n\n"
                "⏳ <i>Please wait for admin approval.</i>",
                reply_markup=back_keyboard(),
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"Channel send error: {e}")
            await update.message.reply_text(
                "❌ <b>Failed to send request.</b> Please contact admin.",
                parse_mode="HTML",
            )

        pending.pop(user.id, None)
        return

    await start(update, context)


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


# ─────────────────────── BROADCAST ───────────────────────

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if user.id != ADMIN_ID:
        await update.message.reply_text("❌ Only admin can use this command!")
        return

    if not context.args:
        await update.message.reply_text(
            "📢 <b>Broadcast kaise karein:</b>\n\n"
            "Command: <code>/broadcast Your message here</code>",
            parse_mode="HTML",
        )
        return

    msg = " ".join(context.args)
    sent = 0
    failed = 0

    await update.message.reply_text(
        f"📤 <b>Broadcast shuru...</b>\n<i>Total users: {len(users)}</i>",
        parse_mode="HTML",
    )

    for uid in list(users.keys()):
        try:
            await context.bot.send_message(
                chat_id=int(uid),
                text=f"📢 <b>ANNOUNCEMENT</b> 📢\n\n{msg}",
                parse_mode="HTML",
            )
            sent += 1
        except Exception:
            failed += 1

    await update.message.reply_text(
        f"✅ <b>Broadcast complete!</b>\n\n"
        f"✔️ Sent: {sent}\n"
        f"❌ Failed: {failed}",
        parse_mode="HTML",
    )


# ─────────────────────── AUTO REMINDER ───────────────────────

async def auto_reminder(context: ContextTypes.DEFAULT_TYPE):
    """Har 5 minute mein active users ko reminder bheje."""
    active_users = [uid for uid, active in bot_active.items() if active]
    if not active_users:
        return

    text = (
        "🔔 <b>REMINDER</b> 🔔\n\n"
        "🏪 <b>FREE FIRE STORE</b> abhi online hai!\n"
        "💎 Naye packs available hain\n"
        "🎬 Demo videos bhi dekhein\n\n"
        "👇 <b>Shop karne ke liye /start bhejein</b>\n\n"
        "<i>Reminder band karne ke liye /stop bhejein</i>"
    )

    for uid in active_users:
        try:
            await context.bot.send_message(
                chat_id=int(uid),
                text=text,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🛒 SHOP NOW", callback_data="shop")],
                    [InlineKeyboardButton("🔕 STOP REMINDER", callback_data="stop_reminder")],
                ]),
                parse_mode="HTML",
            )
        except Exception:
            pass


async def stop_reminder_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    bot_active[str(user.id)] = False
    save_db()
    await query.edit_message_text(
        "🔴 <b>Reminders band kar diye gaye.</b>\n\n"
        "Wapas chalu karne ke liye /start bhejein.",
        parse_mode="HTML",
    )


def main():
    load_db()

    if not BOT_TOKEN:
        print("❌ ERROR: BOT_TOKEN environment variable set nahi hai!")
        return
    if ADMIN_ID == 0:
        print("⚠️  WARNING: ADMIN_ID environment variable set nahi hai!")

    app = Application.builder().token(BOT_TOKEN).build()

    # JobQueue: har 5 minute mein auto_reminder chalaye
    job_queue = app.job_queue
    job_queue.run_repeating(
        auto_reminder,
        interval=REMINDER_INTERVAL * 60,
        first=60,  # pehla reminder 1 minute baad
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CallbackQueryHandler(home, pattern=r"^home$"))
    app.add_handler(CallbackQueryHandler(shop, pattern=r"^shop$"))
    app.add_handler(CallbackQueryHandler(buy, pattern=r"^buy\|"))
    app.add_handler(CallbackQueryHandler(demo, pattern=r"^demo\|"))
    app.add_handler(CallbackQueryHandler(confirm, pattern=r"^confirm$"))
    app.add_handler(CallbackQueryHandler(
        stop_reminder_callback, pattern=r"^stop_reminder$"
    ))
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
