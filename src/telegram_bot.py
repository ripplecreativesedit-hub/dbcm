"""
telegram_bot.py - Telegram approval and creator interaction bot.
"""

import os
import asyncio
import logging
from pathlib import Path
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.request import HTTPXRequest
import telegram.error
import httpx
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, LOGS_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "telegram.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def is_configured() -> bool:
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)


def _get_resilient_bot() -> Bot:
    req = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=30.0,
        read_timeout=60.0,
        write_timeout=60.0,
        media_write_timeout=180.0,
        pool_timeout=15.0
    )
    return Bot(token=TELEGRAM_BOT_TOKEN, request=req)


def notify_telegram(message: str) -> bool:
    if not is_configured():
        logger.warning(f"Telegram not configured. Message skipped: {message[:50]}...")
        return False
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        resp = httpx.post(url, json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "Markdown"
        }, timeout=25)
        return resp.status_code == 200
    except Exception as e:
        logger.error(f"Failed to send Telegram notification: {e}")
        return False


def notify_error(error_details: str):
    logger.error(f"PIPELINE FAILURE: {error_details}")
    notify_telegram(f"🚨 *Pipeline Error Alert*:\n```{error_details[:1000]}```")


async def wait_for_creator_take_async(script: dict, timeout_seconds: int = 1800) -> str:
    if not is_configured():
        logger.warning("Telegram not configured. Defaulting creator take to empty.")
        return ""

    bot = _get_resilient_bot()

    msg = (
        f"🎬 *New AI Video Script Ready for Review*\n\n"
        f"📌 *Title:* {script.get('yt_title')}\n"
        f"🎯 *Hook:* {script.get('hook')}\n\n"
        f"📝 *Body:* {script.get('body')}\n\n"
        f"💡 *Payoff:* {script.get('payoff')}\n"
        f"🔄 *Loop Line:* {script.get('loop_line')}\n"
        f"📣 *CTA:* {script.get('cta')}\n\n"
        f"Add a creator take (your own idea/angle)?"
    )
    keyboard = [[
        InlineKeyboardButton("Yes, add take", callback_data="addtake"),
        InlineKeyboardButton("No, skip", callback_data="skiptake")
    ]]
    reply_markup = InlineKeyboardMarkup(keyboard)

    try:
        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=msg, parse_mode="Markdown", reply_markup=reply_markup)
    except Exception as e:
        logger.warning(f"Could not send markdown preview ({e}), falling back to plain text...")
        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=msg, reply_markup=reply_markup)

    start_offset = 0
    poll_interval = 3
    elapsed = 0
    try:
        updates = await bot.get_updates(offset=-1, timeout=10)
        if updates:
            start_offset = updates[-1].update_id + 1
    except Exception as e:
        logger.warning(f"Initial get_updates warning: {e}")

    want_take = None
    while elapsed < timeout_seconds and want_take is None:
        await asyncio.sleep(poll_interval)
        elapsed += poll_interval
        try:
            new_updates = await bot.get_updates(offset=start_offset, timeout=5)
            for u in new_updates:
                start_offset = u.update_id + 1
                if u.callback_query and str(u.callback_query.message.chat.id) == str(TELEGRAM_CHAT_ID):
                    data = u.callback_query.data
                    await u.callback_query.answer()
                    if data == "addtake":
                        want_take = True
                        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="✏️ Reply with your one-line creator take (or 'skip'):")
                    elif data == "skiptake":
                        want_take = False
                        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="⏭️ Skipping creator take. Proceeding with video generation...")
        except (telegram.error.TimedOut, telegram.error.NetworkError):
            continue
        except Exception as e:
            logger.warning(f"Polling loop exception: {e}")
            await asyncio.sleep(2)

    if want_take is False or want_take is None:
        if want_take is None:
            await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="⏰ Review timed out. Proceeding without creator take...")
        return ""

    # Now wait for text reply
    text_elapsed = 0
    while text_elapsed < timeout_seconds:
        await asyncio.sleep(poll_interval)
        text_elapsed += poll_interval
        try:
            new_updates = await bot.get_updates(offset=start_offset, timeout=5)
            for u in new_updates:
                start_offset = u.update_id + 1
                if u.message and str(u.message.chat_id) == str(TELEGRAM_CHAT_ID) and u.message.text:
                    text = u.message.text.strip()
                    if text.lower() == "skip":
                        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="⏭️ Skipping creator take. Proceeding with video generation...")
                        return ""
                    else:
                        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=f"✅ Added your take: \"{text}\"\nRendering video now...")
                        return text
        except (telegram.error.TimedOut, telegram.error.NetworkError):
            continue
        except Exception as e:
            logger.warning(f"Polling loop exception: {e}")
            await asyncio.sleep(2)

    await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="⏰ Review timed out. Proceeding without creator take...")
    return ""


def request_creator_take(script: dict) -> str:
    try:
        timeout = int(os.getenv("TELEGRAM_TAKE_TIMEOUT", "1800"))
    except ValueError:
        timeout = 1800
    return asyncio.run(wait_for_creator_take_async(script, timeout_seconds=timeout))


async def wait_for_video_approval_async(video_path: Path, script: dict, timeout_seconds: int = 3600) -> bool:
    if not is_configured():
        logger.warning("Telegram not configured. Cannot wait for approval.")
        return False

    bot = _get_resilient_bot()

    caption = (
        f"📹 *Video Rendered Ready for Posting*\n\n"
        f"📌 *Title:* {script.get('yt_title')}\n"
        f"🏷 *Source:* {script.get('source_credit')}\n\n"
        f"Review the video below and click Approve or Reject:"
    )

    keyboard = [[
        InlineKeyboardButton("Approve & Post 🚀", callback_data="approve"),
        InlineKeyboardButton("Reject ❌", callback_data="reject")
    ]]
    reply_markup = InlineKeyboardMarkup(keyboard)

    try:
        with open(video_path, "rb") as video_file:
            await bot.send_video(
                chat_id=TELEGRAM_CHAT_ID,
                video=video_file,
                caption=caption,
                reply_markup=reply_markup,
                parse_mode="Markdown"
            )
    except Exception as e:
        logger.error(f"Error sending video to Telegram: {e}")
        await asyncio.sleep(3)
        with open(video_path, "rb") as video_file:
            await bot.send_video(
                chat_id=TELEGRAM_CHAT_ID,
                video=video_file,
                caption=caption,
                reply_markup=reply_markup
            )

    start_offset = 0
    poll_interval = 3
    elapsed = 0

    try:
        updates = await bot.get_updates(offset=-1, timeout=10)
        if updates:
            start_offset = updates[-1].update_id + 1
    except Exception as e:
        logger.warning(f"Initial get_updates warning: {e}")

    while elapsed < timeout_seconds:
        await asyncio.sleep(poll_interval)
        elapsed += poll_interval
        try:
            new_updates = await bot.get_updates(offset=start_offset, timeout=5)
            for u in new_updates:
                start_offset = u.update_id + 1
                if u.callback_query and str(u.callback_query.message.chat.id) == str(TELEGRAM_CHAT_ID):
                    data = u.callback_query.data
                    await u.callback_query.answer()
                    if data == "approve":
                        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="🎉 Approved! Uploading to YouTube Shorts & Instagram Reels...")
                        return True
                    elif data == "reject":
                        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="🚫 Video rejected. Discarding render.")
                        return False
        except (telegram.error.TimedOut, telegram.error.NetworkError):
            continue
        except Exception as e:
            logger.warning(f"Approval polling exception: {e}")
            await asyncio.sleep(2)

    await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text="⏰ Approval timed out. Video not posted.")
    return False


def request_video_approval(video_path: Path, script: dict) -> bool:
    try:
        timeout = int(os.getenv("TELEGRAM_APPROVAL_TIMEOUT", "3600"))
    except ValueError:
        timeout = 3600
    return asyncio.run(wait_for_video_approval_async(video_path, script, timeout_seconds=timeout))
