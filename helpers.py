import os
import io
import json
import time
import asyncio
import logging
import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import RetryAfter, Forbidden, BadRequest, TimedOut
from config import (
    UPI_ID, PROOF_LINK, IMG1_URL, IMG2_URL, PLANS, HOW_TO_BUY_TEXT,
    DEMO_PHOTOS, DEMO_VIDEOS, ADMIN_ID, TRACKED_MSGS, track_msg,
    db_query, db_execute
)

logger = logging.getLogger(__name__)

BATCH_SIZE = 10
BATCH_SLEEP = 1.0
BROADCAST_LOCK = asyncio.Lock()
_IMG_CACHE = {}
_BG_TASKS = set()

BACKUP_FILE_NAME = "users_backup.json"
_last_backup_msg_id = None
_last_backup_count = -1


def spawn_task(coro):
    task = asyncio.create_task(coro)
    _BG_TASKS.add(task)
    task.add_done_callback(lambda t: _BG_TASKS.discard(t))
    return task


# ================= AUTO BACKUP / RESTORE =================
async def restore_users_from_telegram(bot):
    global _last_backup_msg_id, _last_backup_count
    try:
        chat = await bot.get_chat(ADMIN_ID)
        pinned = chat.pinned_message
        if pinned and pinned.document and pinned.document.file_name == BACKUP_FILE_NAME:
            file = await bot.get_file(pinned.document.file_id)
            data = await file.download_as_bytearray()
            users = json.loads(data.decode("utf-8"))
            for u in users:
                db_execute(
                    "INSERT OR REPLACE INTO users (user_id, first_name, username, started_at) VALUES (?, ?, ?, ?)",
                    (u.get("user_id"), u.get("first_name", "User"), u.get("username", ""), u.get("started_at", ""))
                )
            _last_backup_msg_id = pinned.message_id
            _last_backup_count = len(users)
            logger.info(f"✅ Restored {len(users)} users from pinned backup!")
        else:
            logger.info("ℹ️ No pinned backup found. Starting fresh.")
    except Exception as e:
        logger.info(f"Restore skipped: {e}")


async def backup_users_to_telegram(bot, force=False):
    global _last_backup_msg_id, _last_backup_count
    try:
        rows = db_query("SELECT user_id, first_name, username, started_at FROM users")
        total = len(rows)
        if not force and total == _last_backup_count:
            return
        payload = [
            {"user_id": r[0], "first_name": r[1] or "User", "username": r[2] or "", "started_at": str(r[3]) if r[3] else ""}
            for r in rows
        ]
        json_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        old_id = _last_backup_msg_id
        sent = await bot.send_document(
            chat_id=ADMIN_ID,
            document=io.BytesIO(json_bytes),
            filename=BACKUP_FILE_NAME,
            caption=f"🔄 <b>Users Auto-Backup</b>\n👥 Total Users: <b>{total}</b>\n\n<i>⚠️ Is file ko delete mat karna!</i>",
            parse_mode="HTML",
            disable_notification=True
        )
        try:
            await bot.pin_chat_message(chat_id=ADMIN_ID, message_id=sent.message_id, disable_notification=True)
        except Exception as e:
            logger.warning(f"Pin failed: {e}")

        if old_id and old_id != sent.message_id:
            try:
                await bot.unpin_chat_message(chat_id=ADMIN_ID, message_id=old_id)
            except Exception:
                pass
            try:
                await bot.delete_message(chat_id=ADMIN_ID, message_id=old_id)
            except Exception:
                pass

        _last_backup_msg_id = sent.message_id
        _last_backup_count = total
        logger.info(f"✅ Backup saved ({total} users)")
    except Exception as e:
        logger.error(f"Backup error: {e}")


# ================= SAFE SEND =================
async def safe_send_message(context, chat_id, **kwargs):
    for attempt in range(2):
        try:
            return await context.bot.send_message(chat_id=chat_id, **kwargs)
        except RetryAfter as e:
            if attempt == 0:
                await asyncio.sleep(float(e.retry_after) + 1)
                continue
            return None
        except (Forbidden, BadRequest, TimedOut):
            return None
        except Exception:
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
        except (Forbidden, BadRequest, TimedOut):
            return None
        except Exception:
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
    local_path = os.path.join("images", filename)
    if os.path.exists(local_path):
        try:
            with open(local_path, "rb") as f:
                m = await context.bot.send_photo(chat_id=chat_id, photo=f)
                track_msg(chat_id, chat_id, m.message_id)
                return m
        except Exception:
            pass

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
            _IMG_CACHE[filename] = m.photo[-1].file_id
            track_msg(chat_id, chat_id, m.message_id)
            return m
    except Exception as e:
        logger.error(f"URL image fail {filename}: {e}")
        return None


# ================= UI / KEYBOARDS =================
def build_plans_keyboard():
    keyboard = []
    for idx, plan in enumerate(PLANS):
        keyboard.append([InlineKeyboardButton(
            f"🟢 {plan['name']} (₹{plan['price']})", callback_data=f"plan|{idx}"
        )])
    keyboard.append([
        InlineKeyboardButton("📖 How to Buy", callback_data="howtobuy"),
        InlineKeyboardButton("🆘 Support", callback_data="support")
    ])
    keyboard.append([
        InlineKeyboardButton("🎬 FREE DEMO", callback_data="demo"),
        InlineKeyboardButton("📸 PROOF", url=PROOF_LINK)
    ])
    return keyboard


async def send_plan_list(chat_id, first_name, context):
    text = (
        f"🎬 <b> 🥇 𝐏𝐑𝐄𝐌𝐈𝐔𝐌  𝐂𝐎𝐋𝐋𝐄𝐂𝐓𝐈𝐎𝐍  😋</b>\n"
        f"📦 <b>𝟭 𝗟𝗮𝗸𝗵+ 𝘃𝗶𝗱𝗲𝗼𝘀 𝐀𝐕𝐀𝐈𝐋𝐀𝐁𝐋𝐄 </b>\n"
        f"🔥 <b>𝘽𝙪𝙮 𝘼𝙣𝙙 𝙀𝙣𝙟𝙤𝙮 𝙒𝙖𝙩𝙘𝙝 𝙉𝙤𝙬</b>\n\n"
        f"👋 Hello <b>{first_name}</b>\n\n"
        f"👇 <b>Choose a Plan Below</b> 👇\n💥 💥 💥"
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


async def send_demo_and_plans(chat_id, first_name, context):
    for url in DEMO_PHOTOS[:2]:
        m = await safe_send_photo(context, chat_id, photo=url)
        if m:
            track_msg(chat_id, chat_id, m.message_id)

    for vid in DEMO_VIDEOS[:2]:
        if not vid:
            continue
        try:
            m = await context.bot.send_video(chat_id=chat_id, video=vid)
            track_msg(chat_id, chat_id, m.message_id)
        except Exception as e:
            logger.warning(f"Demo video fail: {e}")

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
        f"⬇️ <b>Neeche tap karke pay karein!</b>"
    )
    kb = [
        [InlineKeyboardButton("🔵 💳 Pay Now • Secure UPI", callback_data=f"pay|{idx}")],
        [InlineKeyboardButton("🔙 Back", callback_data="mainmenu")]
    ]
    msg = await safe_send_message(
        context, chat_id, text=text,
        reply_markup=InlineKeyboardMarkup(kb), parse_mode="HTML"
    )
    if msg:
        track_msg(chat_id, chat_id, msg.message_id)
    return msg


# ================= BROADCAST =================
async def broadcast_one(context, uid, caption, kb, photo_id, track=True):
    if photo_id:
        msg = await safe_send_photo(
            context, uid, photo=photo_id, caption=caption,
            reply_markup=kb, parse_mode="HTML"
        )
        if msg:
            if track:
                track_msg(uid, uid, msg.message_id)
            return True
    msg = await safe_send_message(
        context, uid, text=caption,
        reply_markup=kb, parse_mode="HTML"
    )
    if msg:
        if track:
            track_msg(uid, uid, msg.message_id)
        return True
    return False


async def broadcast_locked(context, users, caption, kb, photo_id=None, tag="broadcast", track=True):
    users = [u for u in users if u[0] != ADMIN_ID]
    if not users:
        return 0, 0
    async with BROADCAST_LOCK:
        logger.info(f"[{tag}] start: {len(users)} users")
        success = failed = 0
        for i in range(0, len(users), BATCH_SIZE):
            batch = users[i:i + BATCH_SIZE]
            results = await asyncio.gather(
                *[broadcast_one(context, uid, caption, kb, photo_id, track) for (uid,) in batch],
                return_exceptions=True
            )
            for r in results:
                if r is True:
                    success += 1
                else:
                    failed += 1
            await asyncio.sleep(BATCH_SLEEP)
        logger.info(f"[{tag}] done: {success} ok, {failed} fail")
        return success, failed


async def broadcast_copy_locked(context, users, from_chat_id, message_ids, reply_markup=None, tag="copy-bc"):
    users = [u for u in users if u[0] != ADMIN_ID]
    if not users:
        return 0, 0

    async def send_one(uid):
        try:
            if len(message_ids) == 1:
                await context.bot.copy_message(
                    chat_id=uid, from_chat_id=from_chat_id,
                    message_id=message_ids[0], reply_markup=reply_markup
                )
            else:
                await context.bot.copy_messages(
                    chat_id=uid, from_chat_id=from_chat_id, message_ids=message_ids
                )
            return True
        except RetryAfter as e:
            await asyncio.sleep(float(e.retry_after) + 1)
            return False
        except Exception:
            return False

    async with BROADCAST_LOCK:
        logger.info(f"[{tag}] start: {len(users)} users")
        success = failed = 0
        for i in range(0, len(users), BATCH_SIZE):
            batch = users[i:i + BATCH_SIZE]
            results = await asyncio.gather(
                *[send_one(uid) for (uid,) in batch],
                return_exceptions=True
            )
            for r in results:
                if r is True:
                    success += 1
                else:
                    failed += 1
            await asyncio.sleep(BATCH_SLEEP)
        logger.info(f"[{tag}] done: {success} ok, {failed} fail")
        return success, failed
