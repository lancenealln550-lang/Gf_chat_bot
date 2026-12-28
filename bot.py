import time
import asyncio
import logging
import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.request import HTTPXRequest
from telegram.error import RetryAfter
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)
from config import (
    BOT_TOKEN, UPI_ID, CHANNEL_ID, ADMIN_ID, PROOF_LINK, DELIVERY_LINK,
    IMG1_URL, IMG2_URL, conn, cur, PLANS, HOW_TO_BUY_TEXT,
    LAST_CB, TRACKED_MSGS, PENDING_PHOTO, PENDING_NAME, PENDING_AMOUNT, PENDING_PKG,
    track_msg, reset_cleanup, generate_qr
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ========== पुराने सारे बॉट मैसेज डिलीट करने का फंक्शन ==========
async def delete_all_tracked(user_id, context):
    for j in context.job_queue.get_jobs_by_name(f"clean_{user_id}"):
        j.schedule_removal()
    msgs = TRACKED_MSGS.pop(user_id, [])
    for chat_id, msg_id in msgs:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except Exception:
            pass

# ========== प्लान लिस्ट कीबोर्ड ==========
def build_plans_keyboard():
    keyboard = []
    for idx, plan in enumerate(PLANS):
        btn_text = f"{plan['name']} (₹{plan['price']})"
        keyboard.append([InlineKeyboardButton(
            btn_text,
            callback_data=f"plan|{idx}"
        )])
    keyboard.append([
        InlineKeyboardButton("📖 How to Buy", callback_data="howtobuy"),
        InlineKeyboardButton("🆘 Support", callback_data="support")
    ])
    keyboard.append([InlineKeyboardButton("📸 PROOF", url=PROOF_LINK)])
    return keyboard

# ========== मुख्य प्लान लिस्ट ==========
async def send_plan_list(chat_id, first_name, context):
    text = (
        f"🎬 <b> 🥇 𝐏𝐑𝐄𝐌𝐈𝐔𝐌  𝐂𝐎𝐋𝐋𝐄𝐂𝐓𝐈𝐎𝐍  😋</b>\n"
        f"📦 <b>𝟭 𝗟𝗮𝗸𝗵+ 𝘃𝗶𝗱𝗲𝗼𝘀 𝐀𝐕𝐀𝐈𝐋𝐀𝐁𝐋𝐄 </b>\n"
        f"🔥 <b>𝘽𝙪𝙮 𝘼𝙣𝙙 𝙀𝙣𝙟𝙤𝙮 𝙒𝙖𝙩𝙘𝙝 𝙉𝙤𝙬</b>\n\n"
        f"👋 Hello <b>{first_name}</b>\n\n"
        f"👇 <b>Choose a Plan Below</b> 👇\n"
        f"💥 💥 💥"
    )
    keyboard = build_plans_keyboard()
    msg = await context.bot.send_message(
        chat_id=chat_id, text=text,
        reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML"
    )
    track_msg(chat_id, chat_id, msg.message_id)
    return msg

# ========== /start कंटेंट (Async इमेज डाउनलोड) ==========
async def send_start_content(chat_id, first_name, context):
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            r1 = await client.get(IMG1_URL)
            r1.raise_for_status()
            m1 = await context.bot.send_photo(chat_id=chat_id, photo=r1.content)
            track_msg(chat_id, chat_id, m1.message_id)

            r2 = await client.get(IMG2_URL)
            r2.raise_for_status()
            m2 = await context.bot.send_photo(chat_id=chat_id, photo=r2.content)
            track_msg(chat_id, chat_id, m2.message_id)
    except Exception as e:
        logger.warning(f"Image load failed: {e}")
        m_err = await context.bot.send_message(
            chat_id=chat_id, text="⚠️ Image load nahi ho payi, thodi der baad try karein."
        )
        track_msg(chat_id, chat_id, m_err.message_id)

    await send_plan_list(chat_id, first_name, context)

# ========== प्लान डिटेल ==========
async def send_plan_detail(chat_id, idx, context):
    plan = PLANS[idx]
    real = plan["price"]
    pname = plan["name"]
    pdesc = plan["desc"]

    text = (
        f"━━━━━━━━━━━━━━━\n"
        f"✨ <b>{pname}</b> ✨\n"
        f"━━━━━━━━━━━━━━━\n"
        f"📌 {pdesc}\n"
        f"💰 Price: <b>₹{real}</b>\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"⬇️ <b>Neeche tap karke pay karein aur turant apna ID paayein!</b>"
    )
    kb = [
        [InlineKeyboardButton("💳 Pay Now • Secure UPI", callback_data=f"pay|{idx}")],
        [InlineKeyboardButton("🔙 Back", callback_data="mainmenu")]
    ]
    msg = await context.bot.send_message(
        chat_id=chat_id, text=text,
        reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
    )
    track_msg(chat_id, chat_id, msg.message_id)
    return msg

# ========== /start ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    cur.execute(
        "INSERT OR REPLACE INTO users (user_id, first_name, username) VALUES (?, ?, ?)",
        (user.id, user.first_name, user.username or "")
    )
    conn.commit()

    await delete_all_tracked(user.id, context)
    reset_cleanup(context.job_queue, user.id)
    await send_start_content(user.id, user.first_name, context)

# ========== बटन कॉलबैक ==========
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    user = query.from_user

    now = time.time()
    last = LAST_CB.get(user.id)
    if last and last[0] == data and now - last[1] < 1.2:
        await query.answer()
        return
    LAST_CB[user.id] = (data, now)

    await query.answer()
    reset_cleanup(context.job_queue, user.id)

    if data.startswith("plan|"):
        idx = int(data.split("|")[1])
        await query.message.delete()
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
        await query.message.delete()
        msg = await query.message.chat.send_photo(
            photo=qr_buf, caption=caption,
            reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
        )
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
        await query.message.delete()
        msg = await query.message.chat.send_message(
            text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
        )
        track_msg(user.id, user.id, msg.message_id)

    elif data == "mainmenu":
        await query.message.delete()
        await send_plan_list(user.id, user.first_name, context)

    elif data == "howtobuy":
        kb = [[InlineKeyboardButton("🔙 Back", callback_data="mainmenu")]]
        await query.message.delete()
        msg = await query.message.chat.send_message(
            HOW_TO_BUY_TEXT,
            reply_markup=InlineKeyboardMarkup(kb),
            parse_mode="HTML"
        )
        track_msg(user.id, user.id, msg.message_id)

    elif data == "support":
        context.user_data["awaiting_support"] = True
        await query.message.delete()
        msg = await query.message.chat.send_message(
            "🆘 <b>Support</b>\n\n"
            "कृपया अपनी समस्या एक ही बार में सीधे टाइप करके भेज दें।\n"
            "हमारी टीम जल्द ही आपसे संपर्क करेगी।",
            parse_mode="HTML"
        )
        track_msg(user.id, user.id, msg.message_id)

    elif data == "shop_now":
        await query.message.delete()
        await send_start_content(user.id, user.first_name, context)

    elif data == "see_now":
        await query.message.delete()
        await send_plan_list(user.id, user.first_name, context)

# ========== मैसेज हैंडलर ==========
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    reset_cleanup(context.job_queue, user.id)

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
        await context.bot.send_message(
            chat_id=CHANNEL_ID, text=caption, parse_mode="HTML"
        )
        r_msg = await update.message.reply_text(
            "✅ हाँ, आपकी प्रॉब्लम एडमिन को भेज दी गई है। जल्द ही आपकी हेल्प की जाएगी!"
        )
        track_msg(user.id, user.id, r_msg.message_id)
        return

    if context.user_data.get("awaiting_screenshot") and update.message.photo:
        amount = context.user_data.get("pending_amount", "N/A")
        pkg = context.user_data.get("pending_pkg", "N/A")
        photo = update.message.photo[-1]
        PENDING_PHOTO[user.id] = photo.file_id
        PENDING_NAME[user.id] = user.first_name
        PENDING_AMOUNT[user.id] = amount
        PENDING_PKG[user.id] = pkg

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
            InlineKeyboardButton("❌ Reject", callback_data=f"reject|{user.id}|{amount}")
        ]]
        await context.bot.send_photo(
            chat_id=CHANNEL_ID, photo=photo.file_id,
            caption=caption, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
        )
        s_msg = await update.message.reply_text(
            "✅ Screenshot receive ho gaya! Admin verify karega, thoda intezaar karein."
        )
        track_msg(user.id, user.id, s_msg.message_id)
        context.user_data["awaiting_screenshot"] = False

# ========== एडमिन अप्रूव / रिजेक्ट ==========
async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.from_user.id != ADMIN_ID:
        await query.answer("⛔ Aap admin nahi hain!", show_alert=True)
        return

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
        link = DELIVERY_LINK
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"🎉 <b>Payment Approved!</b>\n\n"
                    f"💰 Amount: ₹{amount}\n"
                    f"🔗 <b>Aapka Link:</b> {link}\n\n"
                    f"Enjoy! 🎬"
                ),
                parse_mode="HTML"
            )
        except Exception:
            pass
        await query.edit_message_caption(
            caption=query.message.caption + "\n\n✅ <b>APPROVED</b>", parse_mode="HTML"
        )

        cur.execute("SELECT user_id FROM users")
        all_users = cur.fetchall()
        photo_id = PENDING_PHOTO.get(user_id)
        buyer_name = PENDING_NAME.get(user_id, "User")
        pkg = PENDING_PKG.get(user_id, "")
        notif_caption = (
            f"🎉 <b>अभी-अभी एक यूज़र ने सर्विस खरीदी है!</b>\n\n"
            f"👤 <b>Buyer:</b> {buyer_name}\n"
            f"📦 <b>Package:</b> {pkg}\n"
            f"💰 <b>Plan Price:</b> ₹{amount}\n"
            f"✅ <b>Status:</b> Payment Verified\n\n"
            f"👇 <b>आप भी अभी खरीदें — नीचे प्लान पर टैप करें!</b>"
        )
        broadcast_kb = build_plans_keyboard()

        for (uid,) in all_users:
            try:
                sent_msg = None
                if photo_id:
                    try:
                        sent_msg = await context.bot.send_photo(
                            chat_id=uid, photo=photo_id, caption=notif_caption,
                            reply_markup=InlineKeyboardMarkup(broadcast_kb), parse_mode="HTML"
                        )
                    except Exception:
                        sent_msg = await context.bot.send_message(
                            chat_id=uid, text=notif_caption,
                            reply_markup=InlineKeyboardMarkup(broadcast_kb), parse_mode="HTML"
                        )
                else:
                    sent_msg = await context.bot.send_message(
                        chat_id=uid, text=notif_caption,
                        reply_markup=InlineKeyboardMarkup(broadcast_kb), parse_mode="HTML"
                    )
                if sent_msg:
                    track_msg(uid, uid, sent_msg.message_id)
            except RetryAfter as e:
                await asyncio.sleep(e.retry_after)
            except Exception:
                pass
            await asyncio.sleep(0.15)

    elif action == "reject":
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"❌ <b>Payment Rejected</b>\n\n"
                    f"💰 Amount: ₹{amount}\n"
                    f"Aapka payment verify nahi ho paya. Kripya sahi screenshot bhejein ya support se contact karein."
                ),
                parse_mode="HTML"
            )
        except Exception:
            pass
        await query.edit_message_caption(
            caption=query.message.caption + "\n\n❌ <b>REJECTED</b>", parse_mode="HTML"
        )

# ========== /users ==========
async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return
    cur.execute("SELECT user_id, first_name, username, started_at FROM users ORDER BY started_at DESC")
    rows = cur.fetchall()
    if not rows:
        await update.message.reply_text("Abhi tak koi user ne start nahi kiya.")
        return
    text = f"📊 <b>Total Users: {len(rows)}</b>\n\n"
    for i, (uid, name, uname, ts) in enumerate(rows[:50], 1):
        text += f"{i}. {name} | @{uname or 'N/A'} | <code>{uid}</code>\n"
    if len(rows) > 50:
        text += f"\n... aur {len(rows)-50} users"
    await update.message.reply_text(text, parse_mode="HTML")

# ========== /broadcast ==========
async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast आपका मैसेज")
        return
    msg_text = " ".join(context.args)
    cur.execute("SELECT user_id FROM users")
    users = cur.fetchall()
    success = failed = 0
    for (uid,) in users:
        try:
            await context.bot.send_message(chat_id=uid, text=msg_text, parse_mode="HTML")
            success += 1
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after)
            failed += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.15)
    await update.message.reply_text(f"✅ Broadcast done!\nSuccess: {success}\nFailed: {failed}")

# ========== एडमिन रिप्लाई: /user_id message ==========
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
    try:
        await context.bot.send_message(
            chat_id=target_id,
            text=message
        )
        await update.message.reply_text("✅ मैसेज भेज दिया गया।")
    except Exception as e:
        await update.message.reply_text(f"❌ मैसेज नहीं भेजा जा सका: {e}")

# ========== हर 4 घंटे में ऑटो ब्रॉडकास्ट ==========
async def periodic_broadcast(context: ContextTypes.DEFAULT_TYPE):
    cur.execute("SELECT user_id FROM users")
    users = cur.fetchall()
    text = (
        f"🎬 <b>New Video Added!</b>\n\n"
        f"🔥 <b>नया कलेक्शन अपलोड हो गया है!</b>\n"
        f"अभी देखें और मज़ा करें!\n\n"
        f"👇 <b>See Now</b> पर टैप करें"
    )
    kb = [[InlineKeyboardButton("🔥 See Now", callback_data="see_now")]]
    for (uid,) in users:
        try:
            await context.bot.send_message(
                chat_id=uid, text=text,
                reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
            )
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except Exception:
            pass
        await asyncio.sleep(0.15)

# ========== एरर हैंडलर ==========
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Exception while handling update:", exc_info=context.error)

# ========== मेन ==========
def main():
    request = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=10.0,
        httpx_kwargs={
            "limits": httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
                keepalive_expiry=30.0
            )
        }
    )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .request(request)
        .concurrent_updates(True)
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

    app.job_queue.run_repeating(periodic_broadcast, interval=4 * 60 * 60, first=60)

    print("Bot chal raha hai...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
