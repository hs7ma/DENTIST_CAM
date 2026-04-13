# ══════════════════════════════════════════════
#  DentistCam — Multi-stage Dockerfile
#  المرحلة 1: بناء الـ Frontend (Node)
#  المرحلة 2: تشغيل الـ Backend (Python)
# ══════════════════════════════════════════════

# ── المرحلة 1: بناء React ────────────────────
FROM node:20-alpine AS frontend-builder

WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci --prefer-offline

COPY frontend/ ./
RUN npm run build
# ينتج في: /build/backend/static (حسب vite.config.js)


# ── المرحلة 2: Backend Python ───────────────
FROM python:3.11-slim AS backend

# تثبيت الاعتماديات النظامية لـ Pillow
RUN apt-get update && apt-get install -y --no-install-recommends \
    libjpeg-dev \
    zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# تثبيت حزم Python أولاً (للاستفادة من cache)
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# نسخ الكود
COPY backend/ .

# نسخ نتيجة بناء الـ Frontend (يُحوَّل إلى static)
COPY --from=frontend-builder /build/backend/static ./static

# متغيرات بيئية افتراضية (تُكتب فوقها في Railway)
ENV PORT=8000 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE $PORT

# تشغيل عبر Gunicorn + Uvicorn workers
CMD gunicorn main:app \
    --worker-class uvicorn.workers.UvicornWorker \
    --workers 2 \
    --bind 0.0.0.0:$PORT \
    --timeout 120 \
    --keepalive 5 \
    --log-level info \
    --access-logfile -
