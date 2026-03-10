from __future__ import annotations

import asyncio
import logging
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction
from telegram.error import Conflict
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from converter import ConversionError, convert_pdf_to_ppt


logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("pdf-to-ppt-bot")
logging.getLogger("httpx").setLevel(logging.WARNING)

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
RENDER_DPI = int(os.getenv("RENDER_DPI", "200"))
MAX_PDF_MB = int(os.getenv("MAX_PDF_MB", "50"))


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    await update.message.reply_text(
        "Пришли PDF-файл, и я верну .ppt (не .pptx).\n"
        "Для максимальной точности каждая страница вставляется как изображение в слайд."
    )


async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    await update.message.reply_text(
        "Как это работает:\n"
        "1) PDF рендерится по страницам\n"
        "2) Каждая страница ставится на отдельный слайд\n"
        "3) Файл сохраняется как legacy PowerPoint .ppt\n\n"
        "Важно: текст внутри слайда не редактируется (это сделано ради точного сохранения вида)."
    )


async def document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if message is None or message.document is None:
        return

    doc = message.document
    file_name = doc.file_name or "document.pdf"
    suffix = Path(file_name).suffix.lower()

    if suffix != ".pdf":
        await message.reply_text("Нужен именно PDF-файл (.pdf).")
        return

    if doc.file_size and doc.file_size > MAX_PDF_MB * 1024 * 1024:
        await message.reply_text(
            f"Файл слишком большой: {doc.file_size / (1024 * 1024):.1f} MB. Лимит сейчас {MAX_PDF_MB} MB."
        )
        return

    await message.reply_text("Скачиваю PDF и запускаю конвертацию в .ppt ...")
    await context.bot.send_chat_action(chat_id=message.chat_id, action=ChatAction.UPLOAD_DOCUMENT)

    try:
        tg_file = await context.bot.get_file(doc.file_id)
        with tempfile.TemporaryDirectory(prefix="tg_pdf2ppt_") as tmp:
            tmp_dir = Path(tmp)
            pdf_path = tmp_dir / "input.pdf"
            out_ppt = tmp_dir / f"{Path(file_name).stem}.ppt"

            await tg_file.download_to_drive(custom_path=str(pdf_path))

            await context.bot.send_chat_action(chat_id=message.chat_id, action=ChatAction.TYPING)
            await asyncio.to_thread(convert_pdf_to_ppt, pdf_path, out_ppt, RENDER_DPI)

            if not out_ppt.exists():
                raise ConversionError("Конвертация завершилась без выходного .ppt файла.")

            with out_ppt.open("rb") as fh:
                await message.reply_document(
                    document=fh,
                    filename=out_ppt.name,
                    caption="Готово: .ppt",
                )
    except ConversionError as exc:
        logger.exception("Conversion error")
        await message.reply_text(
            "Не удалось собрать .ppt.\n"
            f"Причина: {exc}\n\n"
            "Проверь, установлен ли Microsoft PowerPoint (Windows) или LibreOffice.",
        )
    except Exception as exc:
        logger.exception("Unexpected error")
        await message.reply_text(f"Ошибка: {exc}")


async def unsupported_document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    await update.message.reply_text("Отправь PDF-файл (.pdf).")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    err = context.error
    if isinstance(err, Conflict):
        logger.error("Telegram Conflict: уже запущен другой экземпляр бота (getUpdates).")
        return
    logger.exception("Unhandled bot error", exc_info=err)


def build_application() -> Application:
    if not BOT_TOKEN:
        raise RuntimeError("Не задан TELEGRAM_BOT_TOKEN в переменных окружения или .env")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("help", help_handler))
    app.add_handler(MessageHandler(filters.Document.PDF, document_handler))
    app.add_handler(MessageHandler(filters.Document.ALL, unsupported_document_handler))
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    app = build_application()
    logger.info("Bot started")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
