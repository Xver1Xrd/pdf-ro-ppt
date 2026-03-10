# Telegram PDF -> PPT Bot (legacy `.ppt`)

Бот принимает `PDF` и возвращает **именно `.ppt`** (не `.pptx`) с максимальным сохранением внешнего вида.

## Как сохраняется внешний вид

Чтобы ничего не "съезжало" и фон не пропадал, каждая страница PDF вставляется в слайд **как единое изображение**.

- Плюс: визуально очень точно (фон, шрифты, отступы, картинки на месте)
- Минус: текст на слайде обычно **не редактируемый** (это картинка страницы)

## Требования

- Python 3.10+
- Telegram bot token
- Один из вариантов для получения `.ppt`:
  - **Microsoft PowerPoint (Windows)** (предпочтительно, прямой экспорт в `.ppt`)
  - **LibreOffice** (`soffice`) как fallback для конвертации `.pptx -> .ppt`

## Установка

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Заполни `TELEGRAM_BOT_TOKEN` в `.env`.
Если `soffice` не добавлен в `PATH`, можно указать `SOFFICE_PATH=C:\Program Files\LibreOffice\program\soffice.exe`.

## Запуск

```powershell
python bot.py
```

## Важно

- Если страницы PDF разного размера, PowerPoint-презентация все равно имеет один размер слайда. В таком случае бот центрирует страницы без искажения, но могут появиться поля.
- Если нет ни PowerPoint, ни LibreOffice, бот не сможет выдать `.ppt`.
