import asyncio
from telegram import Update
from store_bot import setup_store_bot
from smart_bot import start_cc_bot

async def main():
    app = setup_store_bot()
    if app:
        await app.initialize()
        await app.start()
        await app.updater.start_polling(allowed_updates=Update.ALL_TYPES)
        print("✅ Store Bot started!")

    cc_client = await start_cc_bot()

    try:
        if cc_client:
            await cc_client.run_until_disconnected()
        else:
            await asyncio.Event().wait()
    finally:
        if app:
            await app.updater.stop()
            await app.stop()
            await app.shutdown()
        if cc_client:
            await cc_client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
