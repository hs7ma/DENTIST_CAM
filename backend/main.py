"""
DentistCam — FastAPI Backend
يستقبل تدفق الفيديو من ESP32-CAM ويبثّه للمتصفح
يوفّر تحليل AI عبر GPT-4o Vision
"""

import asyncio
import base64
import io
import json
import logging
import os
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger("dentistcam")

# ─────────────────────────────────────────────
#  إعداد التطبيق
# ─────────────────────────────────────────────
app = FastAPI(title="DentistCam API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # في الإنتاج: حدّد نطاق الـ Frontend فقط
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
#  المتغيرات البيئية
# ─────────────────────────────────────────────
CAMERA_TOKEN: str = os.getenv("CAMERA_TOKEN", "CHANGE_THIS_SECRET_TOKEN")
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")

# تهيئة OpenAI إذا كان المفتاح موجوداً
openai_client = None
if OPENAI_API_KEY:
    try:
        from openai import AsyncOpenAI
        openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        logger.info("OpenAI client initialized")
    except ImportError:
        logger.warning("openai package not found")

# ─────────────────────────────────────────────
#  مدير الاتصالات (In-Memory)
# ─────────────────────────────────────────────
class ConnectionManager:
    """يدير اتصال الكاميرا واتصالات المشاهدين"""

    def __init__(self):
        self.camera_ws: Optional[WebSocket] = None
        self.camera_connected: bool = False
        self.viewers: list[WebSocket] = []

        # آخر إطار مستلم (bytes خام JPEG)
        self.last_frame: Optional[bytes] = None
        self.last_frame_ts: Optional[str] = None
        self.frames_received: int = 0

    # ── الكاميرا ─────────────────────────────

    async def attach_camera(self, ws: WebSocket):
        self.camera_ws = ws
        self.camera_connected = True
        logger.info("Camera connected")
        await self._broadcast_text({"type": "camera_status", "connected": True})

    async def detach_camera(self):
        self.camera_ws = None
        self.camera_connected = False
        self.last_frame = None
        self.last_frame_ts = None
        logger.info("Camera disconnected")
        await self._broadcast_text({"type": "camera_status", "connected": False})

    # ── المشاهدون ────────────────────────────

    async def add_viewer(self, ws: WebSocket):
        self.viewers.append(ws)
        logger.info("Viewer joined — total: %d", len(self.viewers))
        # إرسال الحالة الحالية فوراً
        await ws.send_text(json.dumps({
            "type": "camera_status",
            "connected": self.camera_connected,
        }))
        # إرسال آخر إطار متاح
        if self.last_frame:
            await self._safe_send_bytes(ws, self.last_frame)

    async def remove_viewer(self, ws: WebSocket):
        if ws in self.viewers:
            self.viewers.remove(ws)
        logger.info("Viewer left — total: %d", len(self.viewers))

    # ── البث ────────────────────────────────

    async def broadcast_frame(self, jpeg: bytes):
        """يخزّن الإطار ويبثّه لجميع المشاهدين"""
        self.last_frame = jpeg
        self.last_frame_ts = datetime.utcnow().isoformat()
        self.frames_received += 1

        if not self.viewers:
            return

        dead: list[WebSocket] = []
        for ws in self.viewers:
            ok = await self._safe_send_bytes(ws, jpeg)
            if not ok:
                dead.append(ws)

        for ws in dead:
            await self.remove_viewer(ws)

    async def send_to_camera(self, msg: dict) -> bool:
        if not self.camera_ws:
            return False
        try:
            await self.camera_ws.send_text(json.dumps(msg))
            return True
        except Exception as exc:
            logger.error("send_to_camera failed: %s", exc)
            return False

    # ── المساعدات ────────────────────────────

    async def _broadcast_text(self, msg: dict):
        dead: list[WebSocket] = []
        for ws in self.viewers:
            try:
                await ws.send_text(json.dumps(msg))
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.remove_viewer(ws)

    @staticmethod
    async def _safe_send_bytes(ws: WebSocket, data: bytes) -> bool:
        try:
            await ws.send_bytes(data)
            return True
        except Exception:
            return False


manager = ConnectionManager()

# ─────────────────────────────────────────────
#  ضغط الإطارات
# ─────────────────────────────────────────────
MAX_FRAME_BYTES = 60 * 1024  # 60 KB


def compress_jpeg(data: bytes, max_bytes: int = MAX_FRAME_BYTES) -> bytes:
    if len(data) <= max_bytes:
        return data
    try:
        img = Image.open(io.BytesIO(data))
        out = io.BytesIO()
        quality = max(30, int(70 * max_bytes / len(data)))
        img.save(out, format="JPEG", quality=quality, optimize=True)
        return out.getvalue()
    except Exception as exc:
        logger.debug("compress_jpeg error: %s", exc)
        return data


# ─────────────────────────────────────────────
#  REST Endpoints
# ─────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "camera": manager.camera_connected,
        "viewers": len(manager.viewers),
        "frames": manager.frames_received,
    }


@app.get("/api/snapshot")
async def snapshot():
    """آخر إطار متاح كـ Base64"""
    if not manager.last_frame:
        raise HTTPException(status_code=404, detail="لا يوجد إطار متاح")
    b64 = base64.b64encode(manager.last_frame).decode()
    return {
        "image": f"data:image/jpeg;base64,{b64}",
        "timestamp": manager.last_frame_ts,
    }


@app.post("/api/analyze")
async def analyze(body: dict):
    """
    تحليل صورة سنية بواسطة GPT-4o Vision.
    body: { "image": "data:image/jpeg;base64,..." }  — اختياري
    إذا لم يُرسَل image → يستخدم آخر إطار من الكاميرا
    """
    if not openai_client:
        raise HTTPException(status_code=503, detail="OpenAI غير مُفعَّل")

    image_data: Optional[str] = body.get("image")

    if not image_data:
        if not manager.last_frame:
            raise HTTPException(status_code=404, detail="لا توجد صورة")
        b64 = base64.b64encode(manager.last_frame).decode()
        image_data = f"data:image/jpeg;base64,{b64}"

    prompt = (
        "أنت طبيب أسنان خبير تحلل صورة سنية داخل الفم. قدّم تقريراً منظماً يشمل:\n\n"
        "**1. الوصف العام**\n"
        "صف ما تراه: عدد الأسنان الظاهرة، موقع الكاميرا، جودة الصورة.\n\n"
        "**2. الحالات الملاحظة**\n"
        "ابحث عن:\n"
        "- نخر الأسنان (Caries / Decay): اللون، الموقع، العمق المحتمل\n"
        "- التهاب اللثة (Gingivitis / Periodontitis): احمرار، تورم، انحسار\n"
        "- ترسبات كلسية (Calculus / Tartar): الموقع، الكمية\n"
        "- بقع وتلوّنات (Staining): خارجية أم داخلية\n"
        "- تآكل المينا أو كسور\n"
        "- أي ملاحظة أخرى مهمة\n\n"
        "**3. التوصيات**\n"
        "اذكر الإجراءات المقترحة لكل مشكلة.\n\n"
        "**4. مستوى الأولوية**\n"
        "صنّف: طبيعي ✅ / يحتاج متابعة دورية ⚠️ / يحتاج علاج قريب 🔶 / يحتاج تدخل عاجل 🔴\n\n"
        "**ملاحظة مهمة:** هذا تحليل أولي مساعد للطبيب وليس بديلاً عن الفحص السريري."
    )

    try:
        response = await openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": image_data, "detail": "high"},
                        },
                    ],
                }
            ],
            max_tokens=1200,
        )
        analysis = response.choices[0].message.content
        return {
            "analysis": analysis,
            "timestamp": datetime.utcnow().isoformat(),
            "model": "gpt-4o",
        }
    except Exception as exc:
        logger.error("OpenAI error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/flash")
async def flash_control(body: dict):
    """التحكم في إضاءة الفلاش (0–255)"""
    brightness = int(body.get("brightness", 0))
    brightness = max(0, min(255, brightness))
    ok = await manager.send_to_camera({"type": "flash", "brightness": brightness})
    return {"success": ok, "brightness": brightness}


@app.post("/api/capture")
async def trigger_capture():
    """طلب التقاط صورة عالية الجودة فوراً"""
    ok = await manager.send_to_camera({"type": "capture"})
    return {"success": ok}


@app.post("/api/quality")
async def set_quality(body: dict):
    """ضبط جودة JPEG (4–40، أقل = أجود)"""
    quality = int(body.get("value", 12))
    quality = max(4, min(40, quality))
    ok = await manager.send_to_camera({"type": "quality", "value": quality})
    return {"success": ok, "quality": quality}


# ─────────────────────────────────────────────
#  WebSocket — الكاميرا
# ─────────────────────────────────────────────

@app.websocket("/ws/camera")
async def camera_ws(ws: WebSocket):
    """نقطة اتصال حصرية لـ ESP32-CAM"""
    await ws.accept()

    # ── المصادقة ───────────────────────────
    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=10.0)
        auth = json.loads(raw)
        if auth.get("type") != "auth" or auth.get("token") != CAMERA_TOKEN:
            await ws.send_text(json.dumps({"type": "error", "message": "Unauthorized"}))
            await ws.close(code=4001)
            return
        await ws.send_text(json.dumps({"type": "auth_ok"}))
    except asyncio.TimeoutError:
        logger.warning("Camera auth timeout")
        await ws.close(code=4008)
        return
    except Exception as exc:
        logger.error("Camera auth error: %s", exc)
        await ws.close(code=4000)
        return

    await manager.attach_camera(ws)

    try:
        while True:
            msg = await ws.receive()

            if "bytes" in msg and msg["bytes"]:
                raw: bytes = msg["bytes"]
                # نتوقع: "FRAME:" + بيانات JPEG
                if raw[:6] == b"FRAME:":
                    jpeg = compress_jpeg(raw[6:])
                    await manager.broadcast_frame(jpeg)

            elif "text" in msg and msg["text"]:
                data = json.loads(msg["text"])
                if data.get("type") == "heartbeat":
                    await ws.send_text(json.dumps({"type": "heartbeat_ack"}))

    except WebSocketDisconnect:
        logger.info("Camera WS disconnected normally")
    except Exception as exc:
        logger.error("Camera WS error: %s", exc)
    finally:
        await manager.detach_camera()


# ─────────────────────────────────────────────
#  WebSocket — المتصفح
# ─────────────────────────────────────────────

@app.websocket("/ws/view")
async def viewer_ws(ws: WebSocket):
    """نقطة اتصال للمتصفح / Dashboard"""
    await ws.accept()
    await manager.add_viewer(ws)

    try:
        while True:
            text = await ws.receive_text()
            msg = json.loads(text)
            cmd = msg.get("type", "")

            if cmd in ("flash", "capture", "quality"):
                await manager.send_to_camera(msg)

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error("Viewer WS error: %s", exc)
    finally:
        await manager.remove_viewer(ws)


# ─────────────────────────────────────────────
#  خدمة الـ Frontend (بعد البناء)
# ─────────────────────────────────────────────
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")


# ─────────────────────────────────────────────
#  تشغيل محلي
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True, log_level="info")
