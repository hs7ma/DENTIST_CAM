"""
Gunicorn configuration for DentistCam
يُستخدم تلقائياً عند تشغيل: gunicorn -c gunicorn.conf.py main:app
"""
import os

# ── Workers ────────────────────────────────────
# قاعدة: (2 × CPU cores) + 1
# على Railway Free: 1 vCPU → 3 workers
workers = int(os.getenv("WEB_CONCURRENCY", 2))
worker_class = "uvicorn.workers.UvicornWorker"

# ── Network ────────────────────────────────────
bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"

# ── Timeouts ───────────────────────────────────
# WebSocket connections are long-lived
timeout = 120       # worker silent timeout
keepalive = 10      # HTTP keep-alive seconds
graceful_timeout = 30

# ── Logging ────────────────────────────────────
accesslog = "-"     # stdout
errorlog = "-"      # stdout
loglevel = "info"
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(D)sµs'

# ── Worker tmp dir ─────────────────────────────
# تسريع الـ heartbeat على Linux
worker_tmp_dir = "/dev/shm" if os.path.exists("/dev/shm") else None
