import time
import asyncio
import logging
import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.request import HTTPXRequest
from telegram.error import RetryAfter, Forbidden, BadRequest, TimedOut
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)
from config import (
    BOT_TOKEN, UPI_ID, CHANNEL_ID, ADMIN_ID, PROOF_LINK, DELIVERY_LINK,
    IMG1_URL, IMG2_URL, PLANS, HOW_TO_BUY_TEXT,
    PROOF_CHANNEL_ID, BOT_START_LINK,
    LAST_CB, TRACKED_MSGS, PENDING_PHOTO, PENDING_NAME, PENDING_AMOUNT, PENDING_PKG,
    track_msg, generate_qr, db_query, db_execute
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ========== Broadcast tuning ==========
BATCH_SIZE = 15          # concurrent sends per batch
BATCH_SLEEP = 0.8        # seconds between batches (~19 msg/sec, safe)
BROADCAST_LOCK = asyncio.Lock()

# ========== Image file_id cache (fast /start after first download) ==========
_IMG_CACHE = {}


# ==================================================================
#  LOW-LEVEL SAFE SEND HELPERS
# ==================================================================
async def try_send_message(context, chat_id, **kwargs):
    try:
        return await context.bot.send_message(chat_id=chat_id, **kwargs)
    except RetryAfter as e:
        await asyncio.sleep(e.retry_after + 1)
        try:
            return await context.bot.send_message(chat_id=chat_id, **kwargs)
        except Exception:
            return None
    except (Forbidden, BadRequest, TimedOut):
        return None
    except Exception as e:
        logger.debug(f"send_message fail {chat_id}: {e}")
        return None


async def try_send_photo(context, chat_id, **kwargs):
    try:
        return await context.bot.send_photo(chat_id=chat_id, **kwargs)
    except RetryAfter as e:
        await asyncio.sleep(e.retry_after + 1)
        try:
            return await context.bot.send_photo(chat_id=chat_id, **kwargs)
        except Exception:
            return None
    except (Forbidden, BadRequest, TimedOut):
        return None
    except Exception as e:
        logger.debug(f"send_photo fail {chat_id}: {e}")
        return None


async def try_delete(context, chat_id, msg_id):
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
    except Exception:
        pass


async def delete_all_tracked(user_id, context):
    """Turant user ke saare tracked messages delete karo"""
    msgs = TRACKED_MSGS.pop(user_id, [])
    for chat_id, msg_id, _ in msgs:
        await try_delete(context, chat_id, msg_id)


# ==================================================================
#  IMAGE SENDING WITH FILE_ID CACHE
# ==================================================================
async def _send_cached_image(context, chat_id, key, url):
    file_id = _IMG_CACHE.get(key)
    if file_id:
        try:
            m = await context.bot.send_photo(chat_id=chat_id, photo=file_id)
            track_msg(chat_id, chat_id, m.message_id)
            return m
        except Exception:
            _IMG_CACHE.pop(key, None)

    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        r = await client.get(url)
        r.raise_for_status()
        m = await context.bot.send_photo(chat_id=chat_id, photo=r.content)
        try:
            _IMG_CACHE[key] = m.photo[-1].file_id
        except Exception:
            pass
        track_msg(chat_id, chat_id, m.message_id)
        return m


# ==================================================================
#  KEYBOARDS
# ==================================================================
def build_plans_keyboard():
    keyboard = []
    for idx, plan in enumerate(PLANS):
        keyboard.append([InlineKeyboardButton(
            f"{plan['name']} (₹{plan['price']})",
            callback_data=f"plan|{idx}"
        )])
    keyboard.append([
        InlineKeyboardButton("📖 How to Buy", callback_data="howtobuy"),
        InlineKeyboardButton("🆘 Support", callback_data="support")
    ])
    keyboard.append([InlineKeyboardButton("📸 PROOF", url=PROOF_LINK)])
    return keyboard


# ==================================================================
#  MAIN PLAN LIST
# ==================================================================
async def send_plan_list(chat_id, first_name, context):
    text = (
        f"🎬 <b> 🥇 𝐏𝐑𝐄𝐌𝐈𝐔𝐌  𝐂𝐎𝐋𝐋𝐄𝐂𝐓𝐈𝐎𝐍  😋</b>\n"
        f"📦 <b>𝟭 𝗟𝗮𝗸𝗵+ 𝘃𝗶𝗱𝗲𝗼𝘀 𝐀𝐕𝐀𝐈𝐋𝐀𝐁𝐋𝐄 </b>\n"
        f"🔥 <b>𝘽𝙪𝙮 𝘼𝙣𝙙 𝙀𝙣𝙟𝙤𝙮 𝙒𝙖𝙩𝙘𝙝 𝙉𝙤𝙬</b>\n\n"
        f"👋 Hello <b>{first_name}</b>\n\n"
        f"👇 <b>Choose a Plan Below</b> 👇\n"
        f"💥 💥 💥"
    )
    msg = await try_send_message(
        context, chat_id,
        text=text,
        reply_markup=InlineKeyboardMarkup(build_plans_keyboard()),
        parse_mode="HTML"
    )
    if msg:
        track_msg(chat_id, chat_id, msg.message_id)
    return msg


# ==================================================================
#  /start CONTENT
# ==================================================================
async def send_start_content(chat_id, first_name, context):
    try:
        await _send_cached_image(context, chat_id, "img1", IMG1_URL)
        await _send_cached_image(context, chat_id, "img2", IMG2_URL)
    except Exception as e:
        logger.warning(f"Image load failed: {e}")
        m_err = await try_send_message(
            context, chat_id,
            text="⚠️ Image load nahi ho payi, thodi der baad try karein."
        )
        if m_err:
            track_msg(chat_id, chat_id, m_err.message_id)

    await send_plan_list(chat_id, first_name, context)


# ==================================================================
#  PLAN DETAIL
# ==================================================================
async def send_plan_detail(chat_id, idx, context):
    plan = PLANS[idx]
    text = (
        f"━━━━━━━━━━━━━━━\n"
        f"✨ <b>{plan['name']}</b> ✨\n"
        f"━━━━━━━━━━━━━━━\n"
        f"📌 {plan['desc']}\n"
        f"💰 Price: <b>₹{plan['price']}</b>\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"⬇️ <b>Neeche tap karke pay karein aur turant apna ID paayein!</b>"
    )
    kb = [
        [InlineKeyboardButton("💳 Pay Now • Secure UPI", callback_data=f"pay|{idx}")],
        [InlineKeyboardButton("🔙 Back", callback_data="mainmenu")]
    ]
    msg = await try_send_message(
        context, chat_id, text=text,
        reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
    )
    if msg:
        track_msg(chat_id, chat_id, msg.message_id)
    return msg


# ==================================================================
#  /start
# ==================================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db_execute(
        "INSERT OR REPLACE INTO users (user_id, first_name, username) VALUES (?, ?, ?)",
        (user.id, user.first_name or "User", user.username or "")
    )
    await delete_all_tracked(user.id, context)
    await send_start_content(user.id, user.first_name or "User", context)


# ==================================================================
#  BUTTON CALLBACKS
# ==================================================================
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

    try:
        if data.startswith("plan|"):
            idx = int(data.split("|")[1])
            await try_delete(context, query.message.chat_id, query.message.message_id)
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
            await try_delete(context, query.message.chat_id, query.message.message_id)
            msg = await try_send_photo(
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
            await try_delete(context, query.message.chat_id, query.message.message_id)
            msg = await try_send_message(
                context, user.id, text=text,
                reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
            )
            if msg:
                track_msg(user.id, user.id, msg.message_id)

        elif data == "mainmenu":
            await try_delete(context, query.message.chat_id, query.message.message_id)
            await send_plan_list(user.id, user.first_name or "User", context)

        elif data == "howtobuy":
            kb = [[InlineKeyboardButton("🔙 Back", callback_data="mainmenu")]]
            await try_delete(context, query.message.chat_id, query.message.message_id)
            msg = await try_send_message(
                context, user.id, text=HOW_TO_BUY_TEXT,
                reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
            )
            if msg:
                track_msg(user.id, user.id, msg.message_id)

        elif data == "support":
            context.user_data["awaiting_support"] = True
            await try_delete(context, query.message.chat_id, query.message.message_id)
            msg = await try_send_message(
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
            await try_delete(context, query.message.chat_id, query.message.message_id)
            await delete_all_tracked(user.id, context)
            await send_start_content(user.id, user.first_name or "User", context)

        elif data == "see_now":
            await try_delete(context, query.message.chat_id, query.message.message_id)
            await send_plan_list(user.id, user.first_name or "User", context)
    except Exception as e:
        logger.warning(f"button_callback error: {e}")


# ==================================================================
#  MESSAGE HANDLER
# ==================================================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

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
        await try_send_message(context, CHANNEL_ID, text=caption, parse_mode="HTML")
        r = await try_send_message(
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
        await try_send_photo(
            context, CHANNEL_ID, photo=photo.file_id,
            caption=caption, reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
        )
        s = await try_send_message(
            context, user.id,
            text="✅ Screenshot receive ho gaya! Admin verify karega, thoda intezaar karein."
        )
        if s:
            track_msg(user.id, user.id, s.message_id)
        context.user_data["awaiting_screenshot"] = False


# ==================================================================
#  BROADCAST ENGINE
# ==================================================================
async def _broadcast_one(context, uid, caption, kb, photo_id):
    """One user ko message bhejo (photo prefer, fallback text)"""
    try:
        if photo_id:
            try:
                msg = await context.bot.send_photo(
                    chat_id=uid, photo=photo_id, caption=caption,
                    reply_markup=kb, parse_mode="HTML"
                )
                track_msg(uid, uid, msg.message_id)
                return True
            except (Forbidden, BadRequest):
                return False
            except RetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except Exception:
                pass  # fallback to text
        msg = await context.bot.send_message(
            chat_id=uid, text=caption,
            reply_markup=kb, parse_mode="HTML"
        )
        track_msg(uid, uid, msg.message_id)
        return True
    except (Forbidden, BadRequest):
        return False
    except RetryAfter as e:
        await asyncio.sleep(e.retry_after + 1)
        try:
            msg = await context.bot.send_message(
                chat_id=uid, text=caption,
                reply_markup=kb, parse_mode="HTML"
            )
            track_msg(uid, uid, msg.message_id)
            return True
        except Exception:
            return False
    except Exception as e:
        logger.debug(f"broadcast_one fail {uid}: {e}")
        return False


async def broadcast_to_users(context, users, caption, kb, photo_id=None):
    """Batch-based broadcast — safe rate, parallel within batch"""
    if not users:
        return 0, 0
    success = failed = 0
    for i in range(0, len(users), BATCH_SIZE):
        batch = users[i:i + BATCH_SIZE]
        results = await asyncio.gather(
            *[_broadcast_one(context, uid, caption, kb, photo_id) for (uid,) in batch],
            return_exceptions=True
        )
        for r in results:
            if r is True:
                success += 1
            else:
                failed += 1
        await asyncio.sleep(BATCH_SLEEP)
    return success, failed


async def broadcast_locked(context, users, caption, kb, photo_id=None, tag="broadcast"):
    """Broadcast with global lock — overlapping broadcast prevent"""
    async with BROADCAST_LOCK:
        logger.info(f"[{tag}] starting: {len(users)} users")
        s, f = await broadcast_to_users(context, users, caption, kb, photo_id)
        logger.info(f"[{tag}] done: {s} ok, {f} fail")
        return s, f


# ==================================================================
#  ADMIN APPROVE / REJECT
# ==================================================================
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

    # ---------- APPROVE ----------
    if action == "approve":
        # 1) Buyer ko DM
        await try_send_message(
            context, user_id,
            text=(
                f"🎉 <b>Payment Approved!</b>\n\n"
                f"💰 Amount: ₹{amount}\n"
                f"🔗 <b>Aapka Link:</b> {DELIVERY_LINK}\n\n"
                f"Enjoy! 🎬"
            ),
            parse_mode="HTML"
        )

        # 2) Channel caption update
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

        # 3) PROOF CHANNEL ko bhejo (sirf "Abhi Kharide" button)
        try:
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
                await try_send_photo(
                    context, PROOF_CHANNEL_ID, photo=photo_id,
                    caption=proof_caption,
                    reply_markup=proof_kb, parse_mode="HTML"
                )
                
