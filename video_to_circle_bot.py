"""
Telegram-бот: превращает обычное видео в кружок (video note).
Версия для деплоя на Railway / любой сервер.
"""

import asyncio
import logging
import os
import subprocess
import tempfile

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
from aiogram.enums import ContentType
import imageio_ffmpeg

# ================== НАСТРОЙКИ ==================
BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError("Не указан BOT_TOKEN. Добавь переменную окружения BOT_TOKEN")

MAX_DURATION = 59
CIRCLE_SIZE = 640
# ==============================================

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()


def convert_to_video_note(input_path: str, output_path: str) -> bool:
    try:
        cmd = [
            FFMPEG_PATH,
            "-y",
            "-i", input_path,
            "-t", str(MAX_DURATION),
            "-vf", f"crop=min(iw\\,ih):min(iw\\,ih),scale={CIRCLE_SIZE}:{CIRCLE_SIZE}",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-pix_fmt", "yuv420p",
            output_path,
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            logger.error(f"FFmpeg ошибка:\n{result.stderr}")
            return False

        return os.path.exists(output_path) and os.path.getsize(output_path) > 0

    except Exception as e:
        logger.error(f"Ошибка конвертации: {e}")
        return False


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Привет! 👋\n\n"
        "Отправь мне любое видео, и я сделаю из него кружок.\n\n"
        "⚠️ Кружок будет максимум 59 секунд.\n"
        "Видео обрезается до квадрата по центру."
    )


@dp.message(F.content_type.in_({ContentType.VIDEO, ContentType.DOCUMENT}))
async def handle_video(message: Message):
    video = message.video or message.document

    if not video:
        await message.answer("Это не похоже на видео 😕")
        return

    if message.document and not (message.document.mime_type or "").startswith("video/"):
        await message.answer("Пришли именно видеофайл.")
        return

    status_msg = await message.answer("⏳ Скачиваю видео...")

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = os.path.join(tmpdir, "input.mp4")
            output_path = os.path.join(tmpdir, "circle.mp4")

            await bot.download(video, destination=input_path)

            await status_msg.edit_text("🎬 Делаю кружок...\nЭто может занять 10–40 секунд")

            success = await asyncio.to_thread(convert_to_video_note, input_path, output_path)

            if not success:
                await status_msg.edit_text("❌ Не удалось обработать видео.\nПопробуй другое или покороче.")
                return

            file_size_mb = os.path.getsize(output_path) / (1024 * 1024)
            if file_size_mb > 20:
                await status_msg.edit_text("⚠️ Файл получился слишком большим.\nПопробуй видео полегче.")
                return

            await status_msg.edit_text("📤 Отправляю кружок...")

            video_note = FSInputFile(output_path)
            await message.answer_video_note(video_note)
            await status_msg.delete()

    except Exception as e:
        logger.exception("Ошибка при обработке")
        await status_msg.edit_text(f"❌ Ошибка:\n<code>{str(e)[:250]}</code>", parse_mode="HTML")


@dp.message()
async def fallback(message: Message):
    await message.answer("Просто отправь мне видео 🎥➡️⚪")


async def main():
    logger.info("Бот запущен и готов к работе")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
