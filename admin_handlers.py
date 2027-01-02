import time
import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ApplicationHandlerStop
from config import (
    CHANNEL_ID, ADMIN_ID, PROOF_CHANNEL_ID, BOT_START_LINK,
    LAST_CB, TRACKED_MSGS, PENDING_PHOTO, PENDING_NAME, PENDING_AMOUNT,
    PENDING_PKG, PENDING_TS, db_query
)
from helpers import (
    safe_send_message, safe_send_photo, safe_delete,
    build_plans_keyboard, broadcast_locked, broadcast_copy_locked,
    spawn_task, backup_users_to_telegram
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
        # Buyer ko link nahi jayega, sirf approval confirmation
        await safe_send_message(
            context, user_id,
            text=(
                f"🎉 <b>Payment Approved!</b>\n\n"
                f"💰 Amount: ₹{amount}\n"
                f"✅ Aapka payment verify ho gaya hai.\n"
                f"📦 Aapka content jald hi bheja jayega!"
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
        return
    if context.args:
        msg_text = " ".join(context.args)
        users = db_query("SELECT user_id FROM users")
        await update.message.reply_text(f"⏳ Broadcasting to {len(users)} users...")
        s, f = await broadcast_locked(context, users, msg_text, None, None, tag="admin-bc")
        await update.message.reply_text(f"✅ Done!\nSuccess: {s}\nFailed: {f}")
        return

    context.user_data["awaiting_broadcast"] = True
    await update.message.reply_text(
        "📢 <b>Broadcast Mode ON!</b>\n\n"
        "Ab apna message bhejein (Text, Photo, Video, Link, Document ya Album).\n\n"
        "❌ Cancel: /cancel",
        parse_mode="HTML"
    )


async def getid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    msg = update.message
    replied = msg.reply_to_message
    if not replied:
        await msg.reply_text("Kisi photo/video par reply karke /getid bhejein.")
        return

    file_id = None
    if replied.photo:
        file_id = replied.photo[-1].file_id
    elif replied.video:
        file_id = replied.video.file_id
    elif replied.document:
        file_id = replied.document.file_id
    elif replied.animation:
        file_id = replied.animation.file_id

    if file_id:
        await msg.reply_text(
            f"✅ <b>File ID:</b>\n<code>{file_id}</code>\n\n"
            f"Isse config.py ke DEMO_VIDEOS / DEMO_PHOTOS me daal do.",
            parse_mode="HTML"
        )
    else:
        await msg.reply_text("❌ Photo/Video reply me nahi mila.")


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    context.user_data["awaiting_broadcast"] = False
    context.user_data["dm_target"] = None
    await update.message.reply_text("✅ Cancelled!")


async def receive_broadcast_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if update.effective_user.id != ADMIN_ID:
        return

    msg = update.message

    if msg.text and msg.text.startswith("/"):
        return

    group_id = msg.media_group_id

    # Album ka follow-up message
    if group_id and group_id in _MEDIA_GROUPS:
        _MEDIA_GROUPS[group_id]["ids"].append(msg.message_id)
        raise ApplicationHandlerStop

    # 1) Direct User DM mode (/user_id ke baad)
    dm_target = context.user_data.get("dm_target")
    if dm_target:
        if group_id:
            _MEDIA_GROUPS[group_id] = {"ids": [msg.message_id], "target": dm_target, "chat_id": msg.chat_id, "type": "dm"}
            spawn_task(_flush_group(context, group_id))
            context.user_data["dm_target"] = None
            raise ApplicationHandlerStop

        context.user_data["dm_target"] = None
        try:
            await context.bot.copy_message(
                chat_id=dm_target, from_chat_id=msg.chat_id, message_id=msg.message_id
            )
            await safe_send_message(context, msg.chat_id, text="✅ User ko bhej diya gaya!")
        except Exception as e:
            await safe_send_message(context, msg.chat_id, text=f"❌ Send fail: {e}")
        raise ApplicationHandlerStop

    # 2) Broadcast mode
    is_broadcast = context.user_data.get("awaiting_broadcast", False)
    if not is_broadcast:
        return

    if group_id:
        _MEDIA_GROUPS[group_id] = {"ids": [msg.message_id], "chat_id": msg.chat_id, "reply_markup": msg.reply_markup, "type": "bc"}
        spawn_task(_flush_group(context, group_id))
        context.user_data["awaiting_broadcast"] = False
        raise ApplicationHandlerStop

    context.user_data["awaiting_broadcast"] = False
    users = db_query("SELECT user_id FROM users")
    await safe_send_message(context, msg.chat_id, text=f"⏳ Broadcasting to {len(users)} users...")
    spawn_task(_do_copy_broadcast(context, msg.chat_id, users, [msg.message_id], msg.reply_markup, "interactive-bc"))
    raise ApplicationHandlerStop


async def _flush_group(context, group_id):
    await asyncio.sleep(1.5)
    data = _MEDIA_GROUPS.pop(group_id, None)
    if not data or not data["ids"]:
        return
    if data.get("type") == "dm":
        try:
            await context.bot.copy_messages(
                chat_id=data["target"], from_chat_id=data["chat_id"], message_ids=data["ids"]
            )
            await safe_send_message(context, data["chat_id"], text="✅ Album user ko bhej diya gaya!")
        except Exception as e:
            await safe_send_message(context, data["chat_id"], text=f"❌ Album fail: {e}")
    else:
        users = db_query("SELECT user_id FROM users")
        await safe_send_message(context, data["chat_id"], text=f"⏳ Broadcasting album ({len(data['ids'])} items) to {len(users)} users...")
        spawn_task(_do_copy_broadcast(context, data["chat_id"], users, data["ids"], data.get("reply_markup"), "album-bc"))


async def _do_copy_broadcast(context, admin_chat_id, users, msg_ids, reply_markup, tag):
    s, f = await broadcast_copy_locked(context, users, admin_chat_id, msg_ids, reply_markup, tag=tag)
    await safe_send_message(context, admin_chat_id, text=f"✅ Broadcast done!\nSuccess: {s}\nFailed: {f}")


async def reply_to_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    parts = update.message.text.split(" ", 1)
    cmd = parts[0][1:]
    if not cmd.isdigit():
        return
    target_id = int(cmd)
    context.user_data["dm_target"] = target_id

    if len(parts) >= 2:
        r = await safe_send_message(context, target_id, text=parts[1])
        context.user_data["dm_target"] = None
        if r:
            await update.message.reply_text("✅ भेज दिया गया।")
        else:
            await update.message.reply_text("❌ नहीं भेजा जा सका।")
        return

    await update.message.reply_text(
        f"📌 <b>Target User ID:</b> <code>{target_id}</code>\n\n"
        f"Ab jo bhejna ho (Video, Photo, Document, Text, Album) bhej dein.\n"
        f"Bot sem-to-sem us user ko bhej dega.\n\n"
        f"❌ Cancel: /cancel",
        parse_mode="HTML"
    )


async def periodic_broadcast(context: ContextTypes.DEFAULT_TYPE):
    users = db_query("SELECT user_id FROM users")
    if not users:
        return
    text = (
        "🔥 <b>NEW ADULT VIDEO PACK ADD</b> 🔥\n"
        "━━━━━━━━━━━━━━━\n\n"
        "💋 <b>WATCH NOW</b>\n"
        "Mom • Son • Brother • Sister\n"
        "📸 Camera Rip • HD Quality\n"
        "🌈 Gay • And More Hot Video Pack Add\n\n"
        "👇 <b>TRY NOW</b>"
    )
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🔴 🛍️ Watch Now", callback_data="shop_now")
    ]])
    await broadcast_locked(context, users, text, kb, None, tag="periodic-30m")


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

    await backup_users_to_telegram(context.bot)


async def health_check(context: ContextTypes.DEFAULT_TYPE):
    r = db_query("SELECT COUNT(*) FROM users")
    total = r[0][0] if r else 0
    logger.info(f"❤ Health: users={total}, tracked={len(TRACKED_MSGS)}")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.error("Exception:", exc_info=context.error)
