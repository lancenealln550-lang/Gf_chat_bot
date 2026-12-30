import time
import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ApplicationHandlerStop
from config import (
    CHANNEL_ID, ADMIN_ID, DELIVERY_LINK, PROOF_CHANNEL_ID, BOT_START_LINK,
    LAST_CB, TRACKED_MSGS, PENDING_PHOTO, PENDING_NAME, PENDING_AMOUNT,
    PENDING_PKG, PENDING_TS, db_query
)
from helpers import (
    safe_send_message, safe_send_photo, safe_delete,
    build_plans_keyboard, broadcast_locked, broadcast_copy_locked, spawn_task
)

logger = logging.getLogger(__name__)

_MEDIA_GROUPS = {}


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
            f"Reply करने के लिए: <code>/{user_id} आपका मैसेज</code>",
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
                f"🔗 <b>Aapka Link:</b> {DELIVERY_LINK}\n\nEnjoy! 🎬"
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
            f"✅ <b>Payment Verified!</b>\n━━━━━━━━━━━━━━━\n\n"
            f"👤 <b>Buyer:</b> {buyer_name}\n"
            f"📦 <b>Service:</b> {pkg}\n"
            f"💰 <b>Price:</b> ₹{amount}\n\n"
            f"━━━━━━━━━━━━━━━\n👇 <b>Abhi Kharide</b>"
        )
        if photo_id:
            await safe_send_photo(
                context, PROOF_CHANNEL_ID, photo=photo_id,
                caption=proof_caption, reply_markup=proof_kb, parse_mode="HTML"
            )
        else:
            await safe_send_message(
                context, PROOF_CHANNEL_ID, text=proof_caption,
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
        spawn_task(broadcast_locked(
            context, users, notif_caption, broadcast_kb, photo_id, tag="approve"
        ))

    elif action == "reject":
        await safe_send_message(
            context, user_id,
            text=(
                f"❌ <b>Payment Rejected</b>\n\n💰 Amount: ₹{amount}\n"
                f"Aapka payment verify nahi ho paya. Sahi screenshot bhejein ya support se contact karein."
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
        await update.message.reply_text("⛔ Sirf admin ke liye.")
        return
    rows = db_query("SELECT user_id, first_name, username FROM users ORDER BY started_at DESC")
    if not rows:
        await update.message.reply_text("Koi user nahi hai.")
        return
    text = f"📊 <b>Total Users: {len(rows)}</b>\n\n"
    for i, (uid, name, uname) in enumerate(rows[:50], 1):
        text += f"{i}. {name} | @{uname or 'N/A'} | <code>{uid}</code>\n"
    if len(rows) > 50:
        text += f"\n... aur {len(rows) - 50} users"
    await update.message.reply_text(text, parse_mode="HTML")


async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Sirf admin ke liye.")
        return

    # Agar /broadcast ke saath text diya hai to seedha bhej do
    if context.args:
        msg_text = " ".join(context.args)
        users = db_query("SELECT user_id FROM users")
        await update.message.reply_text(f"⏳ Broadcasting to {len(users)} users...")
        s, f = await broadcast_locked(context, users, msg_text, None, None, tag="admin-bc")
        await update.message.reply_text(f"✅ Done!\nSuccess: {s}\nFailed: {f}")
        return

    # Interactive mode
    context.user_data["awaiting_broadcast"] = True
    await update.message.reply_text(
        "📢 <b>Broadcast Mode ON!</b>\n\n"
        "Ab apna message bhejein (Text, Photo, Video, Link, Document ya Album).\n"
        "Jo bhi aap bhejenge wo <b>sem-to-sem</b> saare users ko jayega.\n\n"
        "❌ Cancel karne ke liye: /cancel",
        parse_mode="HTML"
    )


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    context.user_data["awaiting_broadcast"] = False
    context.user_data["awaiting_support"] = False
    await update.message.reply_text("✅ Cancelled!")


async def receive_broadcast_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """group=-1 me chalega. Sirf tab intercept karega jab awaiting_broadcast True ho."""
    if not update.message or not update.effective_user:
        return
    if update.effective_user.id != ADMIN_ID:
        return

    msg = update.message
    is_broadcast_mode = context.user_data.get("awaiting_broadcast", False)
    group_id = msg.media_group_id
    in_group = group_id and (group_id in _MEDIA_GROUPS)

    if not is_broadcast_mode and not in_group:
        return  # Normal admin commands/messages ko mat roko

    # Commands ko mat pakdo (/cancel, /users, /12345)
    if msg.text and msg.text.startswith("/"):
        return

    # Album (media group) handling
    if group_id:
        if group_id not in _MEDIA_GROUPS:
            _MEDIA_GROUPS[group_id] = {
                "ids": [],
                "chat_id": msg.chat_id,
                "reply_markup": msg.reply_markup,
            }
            spawn_task(_flush_media_group(context, group_id))
        _MEDIA_GROUPS[group_id]["ids"].append(msg.message_id)
        context.user_data["awaiting_broadcast"] = False
        raise ApplicationHandlerStop

    # Single message
    context.user_data["awaiting_broadcast"] = False
    users = db_query("SELECT user_id FROM users")
    await safe_send_message(
        context, msg.chat_id,
        text=f"⏳ Broadcasting to {len(users)} users..."
    )
    spawn_task(_do_copy_broadcast(
        context, msg.chat_id, users,
        [msg.message_id], msg.reply_markup, "interactive-bc"
    ))
    raise ApplicationHandlerStop


async def _flush_media_group(context, group_id):
    await asyncio.sleep(1.5)
    data = _MEDIA_GROUPS.pop(group_id, None)
    if not data or not data["ids"]:
        return
    users = db_query("SELECT user_id FROM users")
    await safe_send_message(
        context, data["chat_id"],
        text=f"⏳ Broadcasting album ({len(data['ids'])} items) to {len(users)} users..."
    )
    spawn_task(_do_copy_broadcast(
        context, data["chat_id"], users,
        data["ids"], data["reply_markup"], "album-bc"
    ))


async def _do_copy_broadcast(context, admin_chat_id, users, msg_ids, reply_markup, tag):
    s, f = await broadcast_copy_locked(
        context, users, admin_chat_id, msg_ids, reply_markup, tag=tag
    )
    await safe_send_message(
        context, admin_chat_id,
        text=f"✅ Broadcast done!\nSuccess: {s}\nFailed: {f}"
    )


async def reply_to_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    parts = update.message.text.split(" ", 1)
    cmd = parts[0][1:]
    if not cmd.isdigit() or len(parts) < 2:
        return
    r = await safe_send_message(context, int(cmd), text=parts[1])
    if r:
        await update.message.reply_text("✅ भेज दिया गया।")
    else:
        await update.message.reply_text("❌ नहीं भेजा जा सका।")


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
    await broadcast_locked(context, users, text, kb, None, tag="periodic")


async def cleanup_old_msgs(context: ContextTypes.DEFAULT_TYPE):
    now = time.time()
    cutoff = now - 480
    for uid in list(TRACKED_MSGS.keys()):
        keep = []
        for chat_id, msg_id, ts in TRACKED_MSGS.get(uid, []):
            if ts < cutoff:
                await safe_delete(context, chat_id, msg_id)
            else:
                keep.append((chat_id, msg_id, ts))
        if keep:
            TRACKED_MSGS[uid] = keep
        else:
            TRACKED_MSGS.pop(uid, None)
    for uid in list(LAST_CB.keys()):
        if now - LAST_CB[uid][1] > 300:
            LAST_CB.pop(uid, None)
    for uid in list(PENDING_TS.keys()):
        if now - PENDING_TS[uid] > 3600:
            for d in (PENDING_TS, PENDING_PHOTO, PENDING_NAME, PENDING_AMOUNT, PENDING_PKG):
                d.pop(uid, None)


async def health_check(context: ContextTypes.DEFAULT_TYPE):
    r = db_query("SELECT COUNT(*) FROM users")
    total = r[0][0] if r else 0
    logger.info(f"❤ Health: users={total}, tracked={len(TRACKED_MSGS)}")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Exception:", exc_info=context.error)
