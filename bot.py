import os
import time
import asyncio
import logging
import httpx
from aiohttp import web
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.request import HTTPXRequest
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)
from config import (
    BOT_TOKEN, UPI_ID, CHANNEL_ID, ADMIN_ID, DELIVERY_LINK,
    PROOF_CHANNEL_ID, BOT_START_LINK, PLANS, HOW_TO_BUY_TEXT,
    LAST_CB, TRACKED_MSGS, PENDING_PHOTO, PENDING_NAME, PENDING_AMOUNT, PENDING_PKG, PENDING_TS,
    track_msg, generate_qr, db_query, db_execute
)
from helpers import (
    safe_send_message, safe_send_photo, safe_delete,
    delete_all_tracked, send_plan_list, send_start_content,
    send_plan_detail, build_plans_keyboard, broadcast_locked
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

_BG_TASKS = set()
_HEALTH_RUNNER = None


async def start_health_server():
    global _HEALTH_RUNNER
    async def health(request):
        return web.Response(text="OK")
    web_app = web.Application()
    web_app.router.add_get("/", health)
    web_app.router.add_get("/health", health)
    _HEALTH_RUNNER = web.AppRunner(web_app)
    await _HEALTH_RUNNER.setup()
    port = int(os.environ.get("PORT", "8080"))
    site = web.TCPSite(_HEALTH_RUNNER, "0.0.0.0", port)
    await site.start()
    logger.info(f"Health server running on port {port}")


def spawn_task(coro):
    task = asyncio.create_task(coro)
    _BG_TASKS.add(task)
    task.add_done_callback(lambda t: _BG_TASKS.discard(t))
    return task


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    first_name = user.first_name or "User"
    db_execute(
        "INSERT OR REPLACE INTO users (user_id, first_name, username) VALUES (?, ?, ?)",
        (user.id, first_name, user.username or "")
    )
    await delete_all_tracked(user.id, context)
    await send_start_content(user.id, first_name, context)


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    user = query.from_user
    first_name = user.first_name or "User"

    now = time.time()
    last = LAST_CB.get(user.id)
    if last and last[0] == data and now - last[1] < 1.2:
        await query.answer()
        return
    LAST_CB[user.id] = (data, now)
    await query.answer()

    try:
        if data.startswith("plan|"):
            idx = int(data.split("|")[1])
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            await send_plan_detail(user.id, idx, context)

        elif data.startswith("pay|"):
            idx = int(data.split("|")[1])
            plan = PLANS[idx]
            real = plan["price"]
            pname = plan["name"]
            qr_buf = generate_qr(real)
            caption = (
                f"✨ <b>{pname}</b> ✨\n"
                f"━━━━━━━━━━━━━━━\n"
                f"💳 <b>Scan & Pay Securely</b> ✨\n"
                f"━━━━━━━━━━━━━━━\n"
                f"💰 Amount: <b>₹{real}</b>\n"
                f"💳 UPI: <code>{UPI_ID}</code>\n"
                f"━━━━━━━━━━━━━━━\n\n"
                f"📱 Kisi bhi UPI app se ye QR scan karein\n"
                f"✔️ Amount ₹{real} automatically fill ho jayega\n"
                f"📱 Payment ke baad <b>Verify Payment</b> par tap karein aur screenshot bhejein"
            )
            kb = [
                [InlineKeyboardButton("✅ Verify Payment", callback_data=f"ver|{idx}")],
                [InlineKeyboardButton("🔙 Back to Plan", callback_data=f"plan|{idx}")]
            ]
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            msg = await safe_send_photo(
                context, user.id, photo=qr_buf, caption=caption,
                reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
            )
            if msg:
                track_msg(user.id, user.id, msg.message_id)

        elif data.startswith("ver|"):
            idx = int(data.split("|")[1])
            plan = PLANS[idx]
            real = plan["price"]
            pname = plan["name"]
            context.user_data["pending_amount"] = real
            context.user_data["pending_pkg"] = pname
            context.user_data["awaiting_screenshot"] = True
            text = (
                f"📱 <b>Kripya apna payment screenshot ab bhejein</b>\n\n"
                f"✨ Package: <b>{pname}</b>\n"
                f"💰 Amount: ₹{real}\n\n"
                f"Dhyan rakhein ki transaction ID saaf dikh rahi ho."
            )
            kb = [[InlineKeyboardButton("🔙 Back to Plan", callback_data=f"plan|{idx}")]]
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            msg = await safe_send_message(
                context, user.id, text=text,
                reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
            )
            if msg:
                track_msg(user.id, user.id, msg.message_id)

        elif data == "mainmenu":
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            await send_plan_list(user.id, first_name, context)

        elif data == "howtobuy":
            kb = [[InlineKeyboardButton("🔙 Back", callback_data="mainmenu")]]
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            msg = await safe_send_message(
                context, user.id, text=HOW_TO_BUY_TEXT,
                reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
            )
            if msg:
                track_msg(user.id, user.id, msg.message_id)

        elif data == "support":
            context.user_data["awaiting_support"] = True
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            msg = await safe_send_message(
                context, user.id,
                text=(
                    "🆘 <b>Support</b>\n\n"
                    "कृपया अपनी समस्या एक ही बार में सीधे टाइप करके भेज दें।\n"
                    "हमारी टीम जल्द ही आपसे संपर्क करेगी।"
                ),
                parse_mode="HTML"
            )
            if msg:
                track_msg(user.id, user.id, msg.message_id)

        elif data == "shop_now":
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            await delete_all_tracked(user.id, context)
            await send_start_content(user.id, first_name, context)

        elif data == "see_now":
            await safe_delete(context, query.message.chat_id, query.message.message_id)
            await send_plan_list(user.id, first_name, context)

    except Exception as e:
        logger.warning(f"button_callback error: {e}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    user = update.effective_user
    if not user:
        return

    if context.user_data.get("awaiting_support") and update.message.text:
        problem = update.message.text
        context.user_data["awaiting_support"] = False
        caption = (
            f"🆘 <b>New Support Request</b>\n\n"
            f"👤 User: {user.first_name}\n"
            f"🆔 ID: <code>{user.id}</code>\n"
            f"📛 Username: @{user.username or 'N/A'}\n\n"
            f"💬 <b>Problem:</b>\n{problem}\n\n"
            f"✉️ Reply करने के लिए: <code>/{user.id} आपका मैसेज</code>"
        )
        await safe_send_message(context, CHANNEL_ID, text=caption, parse_mode="HTML")
        r = await safe_send_message(
            context, user.id,
            text="✅ हाँ, आपकी प्रॉब्लम एडमिन को भेज दी गई है। जल्द ही आपकी हेल्प की जाएगी!"
        )
        if r:
            track_msg(user.id, user.id, r.message_id)
        return

    if context.user_data.get("awaiting_screenshot") and update.message.photo:
        amount = context.user_data.get("pending_amount", "N/A")
        pkg = context.user_data.get("pending_pkg", "N/A")
        photo = update.message.photo[-1]
        PENDING_PHOTO[user.id] = photo.file_id
        PENDING_NAME[user.id] = user.first_name or "User"
        PENDING_AMOUNT[user.id] = amount
        PENDING_PKG[user.id] = pkg
        PENDING_TS[user.id] = time.time()

        caption = (
            f"🆕 <b>New Payment Verification Request</b>\n\n"
            f"👤 User: {user.first_name}\n"
            f"🆔 ID: <code>{user.id}</code>\n"
            f"📛 Username: @{user.username or 'N/A'}\n"
            f"📦 Package: {pkg}\n"
            f"💰 Amount: ₹{amount}\n\n"
            f"⬇️ <b>Approve ya Reject karein</b>"
        )
        kb = [[
            InlineKeyboardButton("✅ Approve", callback_data=f"approve|{user.id}|{amount}"),
            InlineKeyboardButton("❌ Reject",  callback_data=f"reject|{user.id}|{amount}")
        ]]
        await safe_send_photo(
            context, CHANNEL_ID, photo=photo.file_id,
            caption=caption, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
        )
        s = await safe_send_message(
            context, user.id,
            text="✅ Screenshot receive ho gaya! Admin verify karega, thoda intezaar karein."
        )
        if s:
            track_msg(user.id, user.id, s.message_id)
        context.user_data["awaiting_screenshot"] = False


async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != ADMIN_ID:
        await query.answer("⛔ Aap admin nahi hain!", show_alert=True)
        return
    await query.answer()

    parts = query.data.split("|")
    action = parts[0]

    if action == "reply_user":
        user_id = parts[1]
        await query.message.reply_text(
            f"📌 User ID: <code>{user_id}</code>\n\n"
            f"Reply करने के लिए टाइप करें:\n"
            f"<code>/{user_id} आपका मैसेज</code>",
            parse_mode="HTML"
        )
        return

    user_id = int(parts[1])
    amount = parts[2]

    if action == "approve":
        await safe_send_message(
            context, user_id,
            text=(
                f"🎉 <b>Payment Approved!</b>\n\n"
                f"💰 Amount: ₹{amount}\n"
                f"🔗 <b>Aapka Link:</b> {DELIVERY_LINK}\n\n"
                f"Enjoy! 🎬"
            ),
            parse_mode="HTML"
        )

        if query.message.caption:
            try:
                await query.edit_message_caption(
                    caption=query.message.caption + "\n\n✅ <b>APPROVED</b>",
                    parse_mode="HTML"
                )
            except Exception:
                pass

        photo_id = PENDING_PHOTO.get(user_id)
        buyer_name = PENDING_NAME.get(user_id, "User")
        pkg = PENDING_PKG.get(user_id, "")

        proof_kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🛍️ अभी खरीदें", url=BOT_START_LINK)
        ]])
        proof_caption = (
            f"✅ <b>Payment Verified!</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"👤 <b>Buyer:</b> {buyer_name}\n"
            f"📦 <b>Service:</b> {pkg}\n"
            f"💰 <b>Price:</b> ₹{amount}\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"👇 <b>Abhi Kharide</b>"
        )
        if photo_id:
            await safe_send_photo(
                context, PROOF_CHANNEL_ID, photo=photo_id,
                caption=proof_caption,
                reply_markup=proof_kb, parse_mode="HTML"
            )
        else:
            await safe_send_message(
                context, PROOF_CHANNEL_ID,
                text=proof_caption,
                reply_markup=proof_kb, parse_mode="HTML"
            )

        notif_caption = (
            f"🎉 <b>अभी-अभी एक यूज़र ने सर्विस खरीदी है!</b>\n\n"
            f"👤 <b>Buyer:</b> {buyer_name}\n"
            f"📦 <b>Package:</b> {pkg}\n"
            f"💰 <b>Plan Price:</b> ₹{amount}\n"
            f"✅ <b>Status:</b> Payment Verified\n\n"
            f"👇 <b>आप भी अभी खरीदें — नीचे प्लान पर टैप करें!</b>"
        )
        broadcast_kb = InlineKeyboardMarkup(build_plans_keyboard())
        users = db_query("SELECT user_id FROM users")
        spawn_task(
            broadcast_locked(
                context, users, notif_caption, broadcast_kb, photo_id,
                tag="approve-broadcast"
            )
        )

        PENDING_PHOTO.pop(user_id, None)
        PENDING_NAME.pop(user_id, None)
        PENDING_AMOUNT.pop(user_id, None)
        PENDING_PKG.pop(user_id, None)
        PENDING_TS.pop(user_id, None)

    elif action == "reject":
        await safe_send_message(
            context, user_id,
            text=(
                f"❌ <b>Payment Rejected</b>\n\n"
                f"💰 Amount: ₹{amount}\n"
                f"Aapka payment verify nahi ho paya. Kripya sahi screenshot bhejein ya support se contact karein."
            ),
            parse_mode="HTML"
        )
        if query.message.caption:
            try:
                await query.edit_message_caption(
                    caption=query.message.caption + "\n\n❌ <b>REJECTED</b>",
                    parse_mode="HTML"
                )
            except Exception:
                pass
        PENDING_PHOTO.pop(user_id, None)
        PENDING_NAME.pop(user_id, None)
        PENDING_AMOUNT.pop(user_id, None)
        PENDING_PKG.pop(user_id, None)
        PENDING_TS.pop(user_id, None)


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return
    rows = db_query(
        "SELECT user_id, first_name, username, started_at FROM users ORDER BY started_at DESC"
    )
    if not rows:
        await update.message.reply_text("Abhi tak koi user ne start nahi kiya.")
        return
    text = f"📊 <b>Total Users: {len(rows)}</b>\n\n"
    for i, (uid, name, uname, ts) in enumerate(rows[:50], 1):
        text += f"{i}. {name} | @{uname or 'N/A'} | <code>{uid}</code>\n"
    if len(rows) > 50:
        text += f"\n... aur {len(rows) - 50} users"
    await update.message.reply_text(text, parse_mode="HTML")


async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast आपका मैसेज")
        return
    msg_text = " ".join(context.args)
    users = db_query("SELECT user_id FROM users")
    await update.message.reply_text(f"⏳ Broadcasting to {len(users)} users...")
    s, f = await broadcast_locked(context, users, msg_text, None, None, tag="admin-broadcast")
    await update.message.reply_text(f"✅ Broadcast done!\nSuccess: {s}\nFailed: {f}")


async def reply_to_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    parts = update.message.text.split(" ", 1)
    cmd = parts[0][1:]
    if not cmd.isdigit():
        return
    if len(parts) < 2:
        await update.message.reply_text("Usage: /user_id आपका मैसेज")
        return
    target_id = int(cmd)
    message = parts[1]
    r = await safe_send_message(context, target_id, text=message)
    if r:
        await update.message.reply_text("✅ मैसेज भेज दिया गया।")
    else:
        await update.message.reply_text("❌ मैसेज नहीं भेजा जा सका (user ne block kiya ho sakta hai).")


async def periodic_broadcast(context: ContextTypes.DEFAULT_TYPE):
    users = db_query("SELECT user_id FROM users")
    if not users:
        return
    text = (
        "🎬 <b>NEW 1 LAKH MORE VIDEO PACK ADD</b>\n"
        "━━━━━━━━━━━━━━━\n\n"
        "🔥 <b>WATCH NOW</b>\n"
        "Mom • Son • Brother • Sister\n"
        "📸 Camera Rip • HD Quality\n"
        "🌈 Gay • And More Video Pack Add\n\n"
        "👇 <b>TRY NOW</b>"
    )
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🛍️ Shop Now", callback_data="shop_now")
    ]])
    await broadcast_locked(context, users, text, kb, None, tag="periodic-broadcast")


async def cleanup_old_msgs(context: ContextTypes.DEFAULT_TYPE):
    now = time.time()
    cutoff = now - 480
    for uid in list(TRACKED_MSGS.keys()):
        msgs = TRACKED_MSGS.get(uid, [])
        keep = []
        for chat_id, msg_id, ts in msgs:
            if ts < cutoff:
                await safe_delete(context, chat_id, msg_id)
            else:
                keep.append((chat_id, msg_id, ts))
        if keep:
            TRACKED_MSGS[uid] = keep
        else:
            TRACKED_MSGS.pop(uid, None)
    for uid in list(LAST_CB.keys()):
        entry = LAST_CB.get(uid)
        if entry and now - entry[1] > 300:
            LAST_CB.pop(uid, None)
    for uid in list(PENDING_TS.keys()):
        if now - PENDING_TS[uid] > 3600:
            PENDING_TS.pop(uid, None)
            PENDING_PHOTO.pop(uid, None)
            PENDING_NAME.pop(uid, None)
            PENDING_AMOUNT.pop(uid, None)
            PENDING_PKG.pop(uid, None)


async def health_check(context: ContextTypes.DEFAULT_TYPE):
    r = db_query("SELECT COUNT(*) FROM users")
    total = r[0][0] if r else 0
    logger.info(
        f"❤ Health: users={total}, "
        f"tracked_lists={len(TRACKED_MSGS)}, "
        f"last_cb={len(LAST_CB)}, "
        f"pending={len(PENDING_PHOTO)}"
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Exception while handling update:", exc_info=context.error)


async def post_init(application: Application):
    await start_health_server()


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN missing in Railway Variables!")

    request = HTTPXRequest(
        connection_pool_size=16,
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=10.0,
        httpx_kwargs={
            "limits": httpx.Limits(
                max_connections=40,
                max_keepalive_connections=20,
                keepalive_expiry=30.0,
            )
        },
    )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .request(request)
        .post_init(post_init)
        .concurrent_updates(64)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("users", users_command))
    app.add_handler(CommandHandler("broadcast", broadcast_command))

    app.add_handler(MessageHandler(
        filters.TEXT & filters.User(ADMIN_ID) & filters.Regex(r"^/\d+ "),
        reply_to_user
    ))
    app.add_handler(CallbackQueryHandler(
        button_callback,
        pattern=r"^(plan\||pay\||ver\||mainmenu|howtobuy|support|shop_now|see_now)"
    ))
    app.add_handler(CallbackQueryHandler(
        admin_action,
        pattern=r"^(approve\||reject\||reply_user\|)"
    ))
    app.add_handler(MessageHandler(filters.PHOTO | filters.TEXT, handle_message))
    app.add_error_handler(error_handler)

    app.job_queue.run_repeating(
        periodic_broadcast, interval=2 * 60 * 60, first=60,
        name="periodic_broadcast",
        job_kwargs={"max_instances": 1}
    )
    app.job_queue.run_repeating(
        cleanup_old_msgs, interval=120, first=120,
        name="cleanup_old_msgs",
        job_kwargs={"max_instances": 1}
    )
    app.job_queue.run_repeating(
        health_check, interval=60 * 60, first=60,
        name="health_check",
        job_kwargs={"max_instances": 1}
    )

    logger.info("Bot chal raha hai...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
