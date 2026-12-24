import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)
import config_data as cfg

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    cfg.pending.pop(user.id, None)
    cfg.bot_active[str(user.id)] = True
    cfg.save_db()
    data = cfg.get_user(user.id, user.first_name)
    text = (
        f"🏪 <b>FREE FIRE STORE</b> 🏪\n\n"
        f"💎 <b>Premium Games Key</b>\n"
        f"🔒 <b>100% Secure Payment</b>\n"
        f"🛡️ <b>Safe & Trusted</b>\n\n"
        f"━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {data['name']}\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
        f"💵 <b>Wallet Balance:</b> ₹{data.get('balance', 0)}\n"
        f"━━━━━━━━━━━━━━━━━\n\n"
        f"👇 <b>Tap below to shop now:</b>"
    )
    await update.message.reply_text(text, reply_markup=cfg.main_menu_keyboard(), parse_mode="HTML")

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg.bot_active[str(update.effective_user.id)] = False
    cfg.save_db()
    await update.message.reply_text("🔴 <b>Bot stopped.</b>\nWapas start karne ke liye /start bhejein.", parse_mode="HTML")

async def home(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    cfg.pending.pop(user.id, None)
    data = cfg.get_user(user.id, user.first_name)
    text = (
        f"🏪 <b>FREE FIRE STORE</b> 🏪\n\n"
        f"💎 <b>Premium Games Key</b>\n"
        f"🔒 <b>100% Secure Payment</b>\n"
        f"🛡️ <b>Safe & Trusted</b>\n\n"
        f"━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {data['name']}\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n"
        f"💵 <b>Wallet Balance:</b> ₹{data.get('balance', 0)}\n"
        f"━━━━━━━━━━━━━━━━━\n\n"
        f"👇 <b>Tap below to shop now:</b>"
    )
    try:
        await query.edit_message_text(text, reply_markup=cfg.main_menu_keyboard(), parse_mode="HTML")
    except Exception:
        await context.bot.send_message(chat_id=user.id, text=text, reply_markup=cfg.main_menu_keyboard(), parse_mode="HTML")

async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text = "🛍️ <b>SELECT YOUR CATEGORY</b> 🛍️\n\n👇 <b>Choose a pack below:</b>"
    try:
        await query.edit_message_text(text, reply_markup=cfg.shop_keyboard(), parse_mode="HTML")
    except Exception:
        await context.bot.send_message(chat_id=query.from_user.id, text=text, reply_markup=cfg.shop_keyboard(), parse_mode="HTML")

async def category_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        cat_idx = int(query.data.split("|")[1])
        cat_name, _ = cfg.MAIN_CATEGORIES[cat_idx]
    except (ValueError, IndexError):
        return
    text = (
        f"📦 <b>{cat_name}</b>\n\n"
        f"⏳ <b>Select Duration / Plan:</b>\n"
        f"👇 Niche se apna plan choose karein:"
    )
    try:
        await query.edit_message_text(text, reply_markup=cfg.duration_keyboard(cat_idx), parse_mode="HTML")
    except Exception:
        await context.bot.send_message(chat_id=query.from_user.id, text=text, reply_markup=cfg.duration_keyboard(cat_idx), parse_mode="HTML")

async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        parts = query.data.split("|")
        cat_idx = int(parts[1])
        dur_idx = int(parts[2])
        cat_name, _ = cfg.MAIN_CATEGORIES[cat_idx]
        dur_name, price, details = cfg.DURATIONS[dur_idx]
    except (ValueError, IndexError):
        return

    user = query.from_user
    cfg.pending[user.id] = {
        "product": f"{cat_name} ({dur_name})",
        "price": price,
        "cat_idx": cat_idx,
        "dur_idx": dur_idx,
        "state": "waiting_confirm"
    }
    qr_buf = cfg.make_qr(price)
    caption = (
        f"📦 <b>Product:</b> {cat_name}\n"
        f"⏳ <b>Plan:</b> {dur_name}\n"
        f"💰 <b>Price:</b> ₹{price}\n\n"
        f"📋 <b>Details:</b>\n{details}\n\n"
        f"📱 <b>Scan this QR to pay ₹{price}:</b>\n"
        f"💳 <b>UPI ID:</b> <code>{cfg.UPI_ID}</code>\n\n"
        f"⚠️ <i>Payment ke baad niche CONFIRM PAYMENT dabayein</i>"
    )
    try:
        await query.message.delete()
    except Exception:
        pass
    await context.bot.send_photo(chat_id=user.id, photo=qr_buf, caption=caption, reply_markup=cfg.product_keyboard(cat_idx), parse_mode="HTML")

async def demo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        cat_idx = int(query.data.split("|")[1])
        cat_name, video = cfg.MAIN_CATEGORIES[cat_idx]
    except (ValueError, IndexError):
        return
    text = (
        f"🎬 <b>DEMO VIDEO</b> 🎬\n\n"
        f"📦 <b>Category:</b> {cat_name}\n\n"
        f"🔗 <b>Video Link:</b>\n{video}\n\n"
        f"👆 <i>Video dekhne ke liye button dabayein</i>"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 OPEN VIDEO", url=video)],
        [InlineKeyboardButton("🔙 BACK TO PLANS", callback_data=f"cat|{cat_idx}")],
        [InlineKeyboardButton("🛒 BACK TO SHOP", callback_data="shop")],
    ])
    await query.message.reply_text(text, reply_markup=keyboard, parse_mode="HTML", disable_web_page_preview=True)

async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    if user.id not in cfg.pending:
        await query.message.reply_text("❌ <b>Session expired.</b> /start bhejein.", parse_mode="HTML")
        return
    cfg.pending[user.id]["state"] = "waiting_screenshot"
    await query.message.reply_text("📸 <b>Please send your payment screenshot now.</b>", parse_mode="HTML")

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id not in cfg.pending or cfg.pending[user.id].get("state") != "waiting_screenshot":
        return
    cfg.pending[user.id]["screenshot"] = update.message.photo[-1].file_id
    cfg.pending[user.id]["state"] = "waiting_name"
    await update.message.reply_text("✍️ <b>Now send the name from which you made the payment:</b>", parse_mode="HTML")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text_in = update.message.text.strip()
    if user.id not in cfg.pending:
        await start(update, context)
        return
    if cfg.pending[user.id].get("state") == "waiting_name":
        p = cfg.pending[user.id]
        data = cfg.get_user(user.id, user.first_name)
        channel_text = (
            f"🆕 <b>NEW PAYMENT REQUEST</b> 🆕\n\n"
            f"👤 <b>User Name:</b> {data['name']}\n"
            f"🆔 <b>User ID:</b> <code>{user.id}</code>\n"
            f"📦 <b>Product:</b> {p['product']}\n"
            f"💰 <b>Amount:</b> ₹{p['price']}\n"
            f"✍️ <b>Paid From Name:</b> {text_in}"
        )
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ APPROVE", callback_data=f"approve|{user.id}|{p['price']}"),
            InlineKeyboardButton("❌ REJECT", callback_data=f"reject|{user.id}|{p['price']}")
        ]])
        try:
            await context.bot.send_photo(chat_id=cfg.CHANNEL_ID, photo=p["screenshot"], caption=channel_text, reply_markup=keyboard, parse_mode="HTML")
            await update.message.reply_text("✅ <b>Request sent for verification!</b>\n\n⏳ <i>Please wait for admin approval.</i>", parse_mode="HTML")
        except Exception as e:
            logger.error(f"Channel send error: {e}")
            await update.message.reply_text("❌ <b>Failed to send request.</b> Please contact admin.", parse_mode="HTML")
        cfg.pending.pop(user.id, None)
        return
    await start(update, context)

async def approve_reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != cfg.ADMIN_ID:
        await query.answer("❌ Only admin can do this!", show_alert=True)
        return
    await query.answer()
    action, target_uid, price = query.data.split("|")
    price = int(price)
    u = cfg.get_user(target_uid)
    if action == "approve":
        u["balance"] = u.get("balance", 0) + price
        cfg.save_db()
        try:
            await context.bot.send_message(
                chat_id=int(target_uid),
                text=(
                    f"✅ <b>PAYMENT APPROVED!</b> ✅\n\n"
                    f"💰 <b>₹{price}</b> added to your wallet\n"
                    f"💵 <b>New Balance:</b> ₹{u['balance']}\n\n"
                    f"🔗 <b>Your Link:</b>\n{cfg.SUCCESS_LINK}\n\n"
                    f"🎉 <b>Thank you for your purchase!</b>"
                ),
                parse_mode="HTML"
            )
        except Exception as e:
            logger.error(f"User notify error: {e}")
        try:
            await query.edit_message_caption(caption=query.message.caption + "\n\n✅ <b>APPROVED</b>", parse_mode="HTML")
        except Exception:
            pass
    elif action == "reject":
        try:
            await context.bot.send_message(chat_id=int(target_uid), text="❌ <b>PAYMENT REJECTED</b> ❌\n\nPlease contact support.", parse_mode="HTML")
        except Exception as e:
            logger.error(f"User notify error: {e}")
        try:
            await query.edit_message_caption(caption=query.message.caption + "\n\n❌ <b>REJECTED</b>", parse_mode="HTML")
        except Exception:
            pass

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID: return
    await update.message.reply_text(
        "👑 <b>ADMIN PANEL</b> 👑\n\n"
        "📊 /stats — Total, Old & New users\n"
        "📢 /broadcast &lt;msg&gt; — Sabko message\n"
        "🔔 /setreminder &lt;msg&gt; — Auto reminder change\n"
        "➕ /addbalance &lt;uid&gt; &lt;amt&gt; — Balance add\n"
        "➖ /deductbalance &lt;uid&gt; &lt;amt&gt; — Balance cut\n"
        "🗑 /deluser &lt;uid&gt; — User delete\n"
        "🚫 /ban &lt;uid&gt; — Stop reminders\n"
        "✅ /unban &lt;uid&gt; — Resume reminders\n"
        "🧾 /userlist — All users list\n"
        "🔍 /userinfo &lt;uid&gt; — User details",
        parse_mode="HTML"
    )

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID: return
    total = len(cfg.users)
    active = sum(1 for v in cfg.bot_active.values() if v)
    today = datetime.now().strftime("%Y-%m-%d")
    new_today = sum(1 for u in cfg.users.values() if u.get("joined", "").startswith(today))
    await update.message.reply_text(
        f"📊 <b>BOT STATISTICS</b> 📊\n\n"
        f"👥 <b>Total Users:</b> {total}\n"
        f"🟢 <b>Active Users:</b> {active}\n"
        f"🔴 <b>Inactive Users:</b> {total - active}\n\n"
        f"🆕 <b>New Users (Today):</b> {new_today}\n"
        f"📅 <b>Old Users:</b> {total - new_today}",
        parse_mode="HTML"
    )

async def set_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or not context.args: return
    cfg.reminder_custom_text = " ".join(context.args)
    cfg.save_db()
    await update.message.reply_text("✅ Reminder text updated!")

async def add_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or len(context.args) < 2: return
    uid, amt = context.args[0], int(context.args[1])
    u = cfg.get_user(uid)
    u["balance"] = u.get("balance", 0) + amt
    cfg.save_db()
    await update.message.reply_text(f"✅ Added ₹{amt} to {uid}")

async def deduct_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or len(context.args) < 2: return
    uid, amt = context.args[0], int(context.args[1])
    u = cfg.get_user(uid)
    u["balance"] = max(0, u.get("balance", 0) - amt)
    cfg.save_db()
    await update.message.reply_text(f"✅ Deducted ₹{amt} from {uid}")

async def del_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or not context.args: return
    uid = context.args[0]
    if uid in cfg.users:
        del cfg.users[uid]
        cfg.save_db()
        await update.message.reply_text(f"🗑 Deleted {uid}")

async def ban_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or not context.args: return
    cfg.bot_active[context.args[0]] = False
    cfg.save_db()
    await update.message.reply_text(f"🚫 Banned {context.args[0]}")

async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or not context.args: return
    cfg.bot_active[context.args[0]] = True
    cfg.save_db()
    await update.message.reply_text(f"✅ Unbanned {context.args[0]}")

async def user_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID: return
    lines = ["👥 <b>USERS LIST</b>"] + [f"{'🟢' if cfg.bot_active.get(uid) else '🔴'} <code>{uid}</code> - {u['name']} - ₹{u.get('balance',0)}" for uid, u in cfg.users.items()]
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")

async def user_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or not context.args: return
    uid = context.args[0]
    if uid not in cfg.users:
        await update.message.reply_text("❌ Not found")
        return
    u = cfg.users[uid]
    await update.message.reply_text(
        f"🔍 <b>USER INFO</b>\n\n"
        f"ID: <code>{uid}</code>\n"
        f"Name: {u.get('name')}\n"
        f"Balance: ₹{u.get('balance',0)}\n"
        f"Joined: {u.get('joined')}\n"
        f"Status: {'🟢 Active' if cfg.bot_active.get(uid) else '🔴 Inactive'}",
        parse_mode="HTML"
    )

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != cfg.ADMIN_ID or not context.args: return
    msg = " ".join(context.args)
    sent = 0
    for uid in list(cfg.users.keys()):
        try:
            await context.bot.send_message(chat_id=int(uid), text=f"📢 <b>ANNOUNCEMENT</b>\n\n{msg}", parse_mode="HTML")
            sent += 1
        except Exception:
            pass
    await update.message.reply_text(f"✅ Broadcast sent to {sent} users!")

async def auto_reminder(context: ContextTypes.DEFAULT_TYPE):
    active_users = [uid for uid, active in cfg.bot_active.items() if active]
    for uid in active_users:
        try:
            await context.bot.send_message(
                chat_id=int(uid), text=cfg.reminder_custom_text,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🛒 SHOP NOW", callback_data="shop")],
                    [InlineKeyboardButton("🔕 STOP REMINDER", callback_data="stop_reminder")]
                ]),
                parse_mode="HTML"
            )
        except Exception:
            pass

async def stop_reminder_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cfg.bot_active[str(query.from_user.id)] = False
    cfg.save_db()
    await query.edit_message_text("🔴 <b>Reminders stopped.</b>\n/start to resume.", parse_mode="HTML")

def main():
    cfg.load_db()
    if not cfg.BOT_TOKEN:
        print("❌ ERROR: BOT_TOKEN not set!")
        return
    app = Application.builder().token(cfg.BOT_TOKEN).build()
    app.job_queue.run_repeating(auto_reminder, interval=cfg.REMINDER_INTERVAL * 60, first=60)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("setreminder", set_reminder))
    app.add_handler(CommandHandler("addbalance", add_balance))
    app.add_handler(CommandHandler("deductbalance", deduct_balance))
    app.add_handler(CommandHandler("deluser", del_user))
    app.add_handler(CommandHandler("ban", ban_user))
    app.add_handler(CommandHandler("unban", unban_user))
    app.add_handler(CommandHandler("userlist", user_list))
    app.add_handler(CommandHandler("userinfo", user_info))
    app.add_handler(CommandHandler("broadcast", broadcast))

    app.add_handler(CallbackQueryHandler(home, pattern=r"^home$"))
    app.add_handler(CallbackQueryHandler(shop, pattern=r"^shop$"))
    app.add_handler(CallbackQueryHandler(category_selected, pattern=r"^cat\|"))
    app.add_handler(CallbackQueryHandler(buy, pattern=r"^buy\|"))
    app.add_handler(CallbackQueryHandler(demo, pattern=r"^demo\|"))
    app.add_handler(CallbackQueryHandler(confirm, pattern=r"^confirm$"))
    app.add_handler(CallbackQueryHandler(stop_reminder_callback, pattern=r"^stop_reminder$"))
    app.add_handler(CallbackQueryHandler(approve_reject, pattern=r"^(approve|reject)\|"))

    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print("✅ Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
