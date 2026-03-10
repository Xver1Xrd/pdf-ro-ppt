FROM python:3.13-alpine3.21

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SOFFICE_PATH=/usr/bin/soffice \
    HOME=/home/app

WORKDIR /app

# LibreOffice (headless conversion to legacy .ppt) + fonts for better visual fidelity.
RUN apk add --no-cache \
    tini \
    libreoffice-common \
    libreoffice-impress \
    fontconfig \
    ttf-dejavu \
    font-liberation \
    font-noto \
    font-noto-cjk \
    ca-certificates \
    tzdata \
    && fc-cache -f \
    && adduser -D -h /home/app app \
    && mkdir -p /home/app/.config /home/app/.cache /tmp/pdf2ppt \
    && chown -R app:app /app /home/app /tmp/pdf2ppt

COPY requirements.txt .
RUN python -m pip install --upgrade pip && pip install -r requirements.txt

COPY bot.py converter.py .env.example README.md ./

USER app

ENTRYPOINT ["/sbin/tini", "--"]
CMD ["python", "bot.py"]
