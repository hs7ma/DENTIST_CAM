/**
 * DentistCam Dashboard
 * الواجهة الرئيسية لنظام تصوير الأسنان
 */
import { useState, useCallback } from "react";
import { useCameraStream } from "./hooks/useCameraStream";
import LiveStream from "./components/LiveStream";
import ActionBar from "./components/ActionBar";
import AIReport from "./components/AIReport";
import ConnectionStatus from "./components/ConnectionStatus";

export default function App() {
  const { cameraOnline, wsStatus, frameUrl, fps, setFlash, triggerCapture } =
    useCameraStream();

  const [report, setReport] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeError, setAnalyzeError] = useState(null);

  // ── التقاط صورة ──────────────────────────
  const handleCapture = useCallback(() => {
    triggerCapture();
  }, [triggerCapture]);

  // ── تحليل AI ─────────────────────────────
  const handleAnalyze = useCallback(async () => {
    setAnalyzing(true);
    setAnalyzeError(null);
    setReport(null);

    try {
      const res = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}), // السيرفر يستخدم آخر إطار تلقائياً
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail ?? "خطأ غير معروف");
      }

      const data = await res.json();
      setReport(data);
    } catch (err) {
      setAnalyzeError(err.message);
    } finally {
      setAnalyzing(false);
    }
  }, []);

  return (
    <div className="min-h-screen bg-gray-950 text-white flex flex-col" dir="rtl">

      {/* ── Header ───────────────────────────── */}
      <header className="border-b border-gray-800 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-2xl">🦷</span>
          <div>
            <h1 className="text-base font-bold text-white leading-none">
              DentistCam
            </h1>
            <p className="text-xs text-gray-500 mt-0.5">نظام تصوير الأسنان المباشر</p>
          </div>
        </div>
        <ConnectionStatus
          wsStatus={wsStatus}
          cameraOnline={cameraOnline}
          fps={fps}
        />
      </header>

      {/* ── Main Layout ─────────────────────── */}
      <main className="flex-1 grid grid-cols-1 lg:grid-cols-3 gap-4 p-4 lg:p-6">

        {/* عمود البث (يأخذ 2/3 في الشاشات الكبيرة) */}
        <div className="lg:col-span-2 flex flex-col gap-4">
          <LiveStream frameUrl={frameUrl} cameraOnline={cameraOnline} />
          <ActionBar
            cameraOnline={cameraOnline}
            onCapture={handleCapture}
            onAnalyze={handleAnalyze}
            onFlash={setFlash}
            analyzing={analyzing}
          />
        </div>

        {/* عمود التقرير */}
        <div className="flex flex-col">
          <div className="flex-1 bg-gray-900 rounded-xl border border-gray-700 p-4 overflow-hidden flex flex-col">
            <div className="flex items-center gap-2 mb-4 pb-3 border-b border-gray-700">
              <span className="w-2 h-2 rounded-full bg-violet-500" />
              <h2 className="text-sm font-semibold text-gray-200">
                تقرير التحليل الطبي
              </h2>
            </div>
            <div className="flex-1 overflow-y-auto no-scrollbar">
              <AIReport
                report={report}
                loading={analyzing}
                error={analyzeError}
              />
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
