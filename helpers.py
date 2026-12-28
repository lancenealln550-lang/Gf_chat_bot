import os
import time
import asyncio
import logging
import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import RetryAfter, Forbidden, BadRequest, TimedOut
from config import (
    UPI_ID, PROOF_LINK, IMG1_URL, IMG2_URL, PLANS, HOW_TO_BUY_TEXT,
    TRACKED_MSGS, track_msg
)

logger = logging.getLogger(__name__)

BATCH_SIZE = 10
BATCH_SLEEP = 1.0
BROADCAST_LOCK = asyncio.Lock()
_IMG_CACHE = {}


async def safe_send_message(context, chat_id, **kwargs):
    for attempt in range(2):
        try:
            return await context.bot.send_message(chat_id=chat_id, **kwargs)
        except RetryAfter as e:
            if attempt == 0:
                await asyncio.sleep(float(e.retry_after) + 1)
                continue
            return None
        except (Forbidden, BadRequest, TimedOut) as e:
            logger.error(f"send_message error {chat_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"send_message fail {chat_id}: {e}")
            return None
    return None


async def safe_send_photo(context, chat_id, **kwargs):
    for attempt in range(2):
        try:
            return await context.bot.send_photo(chat_id=chat_id, **kwargs)
        except RetryAfter as e:
            if attempt == 0:
                await asyncio.sleep(float(e.retry_after) + 1)
                continue
            return None
        except (Forbidden, BadRequest, TimedOut) as e:
            logger.error(f"send_photo error {chat_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"send_photo fail {chat_id}: {e}")
            return None
    return None


async def safe_delete(context, chat_id, msg_id):
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
    except Exception:
        pass


async def delete_all_tracked(user_id, context):
    msgs = TRACKED_MSGS.pop(user_id, [])
    for chat_id, msg_id, _ in msgs:
        await safe_delete(context, chat_id, msg_id)


async def send_cached_image(context, chat_id, filename, url):
    # 1) Local images folder se instant bhejo
    local_path = os.path.join("images", filename)
    if os.path.exists(local_path):
        try:
            with open(local_path, "rb") as f:
                m = await context.bot.send_photo(chat_id=chat_id, photo=f)
                track_msg(chat_id, chat_id, m.message_id)
                return m
        except Exception as e:
            logger.error(f"Local image send fail {filename}: {e}")

    # 2) Fallback: URL se download
    file_id = _IMG_CACHE.get(filename)
    if file_id:
        try:
            m = await context.bot.send_photo(chat_id=chat_id, photo=file_id)
            track_msg(chat_id, chat_id, m.message_id)
            return m
        except Exception:
            _IMG_CACHE.pop(filename, None)

    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            r = await client.get(url)
            r.raise_for_status()
            m = await context.bot.send_photo(chat_id=chat_id, photo=r.content)
            try:
                _IMG_CACHE[filename] = m.photo[-1].file_id
            except Exception:
                pass
            track_msg(chat_id, chat_id, m.message_id)
            return m
    except Exception as e:
        logger.error(f"URL image fail {filename}: {e}")
        return None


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


async def send_plan_list(chat_id, first_name, context):
    text = (
        f"🎬 <b> 🥇 𝐏𝐑𝐄𝐌𝐈𝐔𝐌  𝐂𝐎𝐋𝐋𝐄𝐂𝐓𝐈𝐎𝐍  😋</b>\n"
        f"📦 <b>𝟭 𝗟𝗮𝗸𝗵+ 𝘃𝗶𝗱𝗲𝗼𝘀 𝐀𝐕𝐀𝐈𝐋𝐀𝐁𝐋𝐄 </b>\n"
        f"🔥 <b>𝘽𝙪𝙮 𝘼𝙣𝙙 𝙀𝙣𝙟𝙤𝙮 𝙒𝙖𝙩𝙘𝙝 𝙉𝙤𝙬</b>\n\n"
        f"👋 Hello <b>{first_name}</b>\n\n"
        f"👇 <b>Choose a Plan Below</b> 👇\n"
        f"💥 💥 💥"
    )
    msg = await safe_send_message(
        context, chat_id, text=text,
        reply_markup=InlineKeyboardMarkup(build_plans_keyboard()),
        parse_mode="HTML"
    )
    if msg:
        track_msg(chat_id, chat_id, msg.message_id)
    return msg


async def send_start_content(chat_id, first_name, context):
    await send_cached_image(context, chat_id, "image1.jpg", IMG1_URL)
    await send_cached_image(context, chat_id, "image2.jpeg", IMG2_URL)
    await send_plan_list(chat_id, first_name, context)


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
    msg = await safe_send_message(
        context, chat_id, text=text,
        reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
    )
    if msg:
        track_msg(chat_id, chat_id, msg.message_id)
    return msg


async def broadcast_one(context, uid, caption, kb, photo_id):
    if photo_id:
        msg = await safe_send_photo(
            context, uid, photo=photo_id, caption=caption,
            reply_markup=kb, parse_mode="HTML"
        )
        if msg:
            track_msg(uid, uid, msg.message_id)
            return True

    msg = await safe_send_message(
        context, uid, text=caption,
        reply_markup=kb, parse_mode="HTML"
    )
    if msg:
        track_msg(uid, uid, msg.message_id)
        return True
    return False


async def broadcast_to_users(context, users, caption, kb, photo_id=None):
    if not users:
        return 0, 0
    success = 0
    failed = 0
    for i in range(0, len(users), BATCH_SIZE):
        batch = users[i:i + BATCH_SIZE]
        results = await asyncio.gather(
            *[broadcast_one(context, uid, caption, kb, photo_id) for (uid,) in batch],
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
    async with BROADCAST_LOCK:
        logger.info(f"[{tag}] starting: {len(users)} users")
        s, f = await broadcast_to_users(context, users, caption, kb, photo_id)
        logger.info(f"[{tag}] done: {s} ok, {f} fail")
        return s, f
