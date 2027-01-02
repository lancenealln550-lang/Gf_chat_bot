import os
import logging
import httpx
from aiohttp import web
from telegram.request import HTTPXRequest
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters
)
from config import BOT_TOKEN, ADMIN_ID
from handlers import start, button_callback, handle_message
from admin_handlers import (
    admin_action, users_command, broadcast_command, cancel_command,
    getid_command, receive_broadcast_message, reply_to_user,
    periodic_broadcast, cleanup_old_msgs, health_check, error_handler
)
from helpers import restore_users_from_telegram, backup_users_to_telegram

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


async def start_health_server():
    async def health(request):
        return web.Response(text="OK")
    web_app = web.Application()
    web_app.router.add_get("/", health)
    web_app.router.add_get("/health", health)
    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.environ.get("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Health server running on port {port}")


async def post_init(application: Application):
    await start_health_server()
    try:
        me = await application.bot.get_me()
        logger.info(f"BOT ONLINE AS: @{me.username}")
        await application.bot.delete_webhook(drop_pending_updates=True)
        logger.info("Webhook cleared!")
    except Exception as e:
        logger.error(f"post_init error: {e}")
    await restore_users_from_telegram(application.bot)
    await backup_users_to_telegram(application.bot)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN missing!")

    request = HTTPXRequest(
        connection_pool_size=16,
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=10.0,
        httpx_kwargs={"limits": httpx.Limits(max_connections=40, max_keepalive_connections=20)}
    )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .request(request)
        .post_init(post_init)
        .concurrent_updates(True)
        .build()
    )

    app.add_handler(MessageHandler(
        filters.ALL & filters.User(ADMIN_ID),
        receive_broadcast_message
    ), group=-1)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("users", users_command))
    app.add_handler(CommandHandler("broadcast", broadcast_command))
    app.add_handler(CommandHandler("cancel", cancel_command))
    app.add_handler(CommandHandler("getid", getid_command))

    app.add_handler(MessageHandler(
        filters.TEXT & filters.User(ADMIN_ID) & filters.Regex(r"^/\d+"),
        reply_to_user
    ))
    app.add_handler(CallbackQueryHandler(
        button_callback,
        pattern=r"^(plan\||pay\||ver\||mainmenu|howtobuy|support|demo|shop_now|see_now)"
    ))
    app.add_handler(CallbackQueryHandler(
        admin_action,
        pattern=r"^(approve\||reject\||reply_user\|)"
    ))
    app.add_handler(MessageHandler(filters.PHOTO | filters.TEXT, handle_message))
    app.add_error_handler(error_handler)

    app.job_queue.run_repeating(
        periodic_broadcast, interval=30 * 60, first=60,
        name="periodic_broadcast", job_kwargs={"max_instances": 1}
    )
    app.job_queue.run_repeating(
        cleanup_old_msgs, interval=120, first=120,
        name="cleanup_old_msgs", job_kwargs={"max_instances": 1}
    )
    app.job_queue.run_repeating(
        health_check, interval=60 * 60, first=60,
        name="health_check", job_kwargs={"max_instances": 1}
    )

    logger.info("Bot chal raha hai...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
