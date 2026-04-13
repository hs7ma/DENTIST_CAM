/**
 * useCameraStream
 * يدير اتصال WebSocket مع سيرفر DentistCam
 * يستقبل إطارات JPEG ثنائية ويحوّلها لـ Object URL
 */

import { useCallback, useEffect, useRef, useState } from "react";

const WS_URL =
  import.meta.env.VITE_WS_URL ||
  (window.location.protocol === "https:"
    ? `wss://${window.location.host}/ws/view`
    : `ws://${window.location.host}/ws/view`);

export function useCameraStream() {
  const [cameraOnline, setCameraOnline] = useState(false);
  const [wsStatus, setWsStatus] = useState("disconnected"); // connecting | connected | disconnected
  const [frameUrl, setFrameUrl] = useState(null);
  const [fps, setFps] = useState(0);

  const wsRef = useRef(null);
  const prevUrlRef = useRef(null);
  const frameCountRef = useRef(0);
  const fpsTimerRef = useRef(null);
  const reconnectRef = useRef(null);
  const mountedRef = useRef(true);

  // FPS counter
  useEffect(() => {
    fpsTimerRef.current = setInterval(() => {
      if (mountedRef.current) {
        setFps(frameCountRef.current);
        frameCountRef.current = 0;
      }
    }, 1000);
    return () => clearInterval(fpsTimerRef.current);
  }, []);

  const connect = useCallback(() => {
    if (!mountedRef.current) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    setWsStatus("connecting");
    const ws = new WebSocket(WS_URL);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      if (!mountedRef.current) return;
      setWsStatus("connected");
      clearTimeout(reconnectRef.current);
    };

    ws.onmessage = (evt) => {
      if (!mountedRef.current) return;

      if (evt.data instanceof ArrayBuffer) {
        // إطار JPEG — نحوّله لـ Blob URL
        const blob = new Blob([evt.data], { type: "image/jpeg" });
        const url = URL.createObjectURL(blob);
        setFrameUrl(url);
        frameCountRef.current++;

        // تحرير الـ URL السابق لمنع memory leaks
        if (prevUrlRef.current) {
          URL.revokeObjectURL(prevUrlRef.current);
        }
        prevUrlRef.current = url;
      } else {
        // رسالة JSON (حالة الكاميرا)
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "camera_status") {
            setCameraOnline(msg.connected);
          }
        } catch {
          /* تجاهل */
        }
      }
    };

    ws.onclose = () => {
      if (!mountedRef.current) return;
      setWsStatus("disconnected");
      setCameraOnline(false);
      // إعادة الاتصال بعد 3 ثوانٍ
      reconnectRef.current = setTimeout(connect, 3000);
    };

    ws.onerror = () => {
      ws.close();
    };
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    connect();
    return () => {
      mountedRef.current = false;
      clearTimeout(reconnectRef.current);
      wsRef.current?.close();
      if (prevUrlRef.current) URL.revokeObjectURL(prevUrlRef.current);
    };
  }, [connect]);

  // أوامر للكاميرا
  const sendCommand = useCallback((cmd) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(cmd));
    }
  }, []);

  const setFlash = useCallback(
    (brightness) => sendCommand({ type: "flash", brightness }),
    [sendCommand]
  );

  const triggerCapture = useCallback(
    () => sendCommand({ type: "capture" }),
    [sendCommand]
  );

  const setQuality = useCallback(
    (value) => sendCommand({ type: "quality", value }),
    [sendCommand]
  );

  return {
    cameraOnline,
    wsStatus,
    frameUrl,
    fps,
    setFlash,
    triggerCapture,
    setQuality,
  };
}
