import time
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import (
    UPI_ID, CHANNEL_ID, PLANS, HOW_TO_BUY_TEXT, LAST_CB,
    PENDING_PHOTO, PENDING_NAME, PENDING_AMOUNT, PENDING_PKG, PENDING_TS,
    track_msg, generate_qr, db_execute
)
from helpers import (
    safe_send_message, safe_send_photo, safe_delete,
    delete_all_tracked, send_plan_list, send_start_content,
    send_plan_detail, send_demo_and_plans
)

logger = logging.getLogger(__name__)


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

        elif data == "demo":
            await delete_all_tracked(user.id, context)
            await send_demo_and_plans(user.id, first_name, context)

        elif data.startswith("pay|"):
            idx = int(data.split("|")[1])
            plan = PLANS[idx]
            real, pname = plan["price"], plan["name"]
            qr_buf = generate_qr(real)
            caption = (
                f"✨ <b>{pname}</b> ✨\n━━━━━━━━━━━━━━━\n"
                f"💳 <b>Scan & Pay Securely</b> ✨\n━━━━━━━━━━━━━━━\n"
                f"💰 Amount: <b>₹{real}</b>\n💳 UPI: <code>{UPI_ID}</code>\n"
                f"━━━━━━━━━━━━━━━\n\n"
                f"📱 QR scan karein ya UPI ID par pay karein\n"
                f"📱 Payment ke baad <b>Verify Payment</b> par tap karein"
            )
            kb = [
                [InlineKeyboardButton("🟢 ✅ Verify Payment", callback_data=f"ver|{idx}")],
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
            real, pname = plan["price"], plan["name"]
            context.user_data["pending_amount"] = real
            context.user_data["pending_pkg"] = pname
            context.user_data["awaiting_screenshot"] = True
            text = (
                f"📱 <b>Kripya payment screenshot bhejein</b>\n\n"
                f"✨ Package: <b>{pname}</b>\n💰 Amount: ₹{real}\n\n"
                f"Dhyan rakhein ki Transaction ID saaf dikhe."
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
                text="🆘 <b>Support</b>\n\nअपनी समस्या एक बार में टाइप करके भेजें।",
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
        logger.error(f"button_callback error: {e}")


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
            f"👤 User: {user.first_name}\n🆔 ID: <code>{user.id}</code>\n"
            f"📛 Username: @{user.username or 'N/A'}\n\n"
            f"💬 <b>Problem:</b>\n{problem}\n\n"
            f"✉️ Reply: <code>/{user.id} आपका मैसेज</code>"
        )
        await safe_send_message(context, CHANNEL_ID, text=caption, parse_mode="HTML")
        r = await safe_send_message(
            context, user.id,
            text="✅ आपकी प्रॉब्लम एडमिन को भेज दी गई है!"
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
            f"👤 User: {user.first_name}\n🆔 ID: <code>{user.id}</code>\n"
            f"📛 Username: @{user.username or 'N/A'}\n"
            f"📦 Package: {pkg}\n💰 Amount: ₹{amount}\n\n"
            f"⬇️ <b>Approve ya Reject karein</b>"
        )
        kb = [[
            InlineKeyboardButton("🟢 ✅ Approve", callback_data=f"approve|{user.id}|{amount}"),
            InlineKeyboardButton("🔴 ❌ Reject",  callback_data=f"reject|{user.id}|{amount}")
        ]]
        await safe_send_photo(
            context, CHANNEL_ID, photo=photo.file_id,
            caption=caption, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
        )
        s = await safe_send_message(
            context, user.id,
            text="✅ Screenshot receive ho gaya! Admin verify karega."
        )
        if s:
            track_msg(user.id, user.id, s.message_id)
        context.user_data["awaiting_screenshot"] = False
