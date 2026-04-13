/**
 * نافذة البث المباشر
 * تعرض إطارات JPEG القادمة من الـ WebSocket
 */
export default function LiveStream({ frameUrl, cameraOnline }) {
  return (
    <div className="relative w-full aspect-video bg-gray-900 rounded-xl overflow-hidden border border-gray-700 shadow-2xl">

      {/* الإطار */}
      {frameUrl ? (
        <img
          src={frameUrl}
          alt="بث مباشر"
          className="w-full h-full object-contain"
          draggable={false}
        />
      ) : (
        /* شاشة لا إشارة */
        <div className="flex flex-col items-center justify-center w-full h-full gap-3 text-gray-500">
          <svg
            className="w-16 h-16 opacity-30"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={1.5}
              d="M15 10l4.553-2.069A1 1 0 0121 8.82v6.36a1 1 0 01-1.447.894L15 14M4 8h8a2 2 0 012 2v4a2 2 0 01-2 2H4a2 2 0 01-2-2v-4a2 2 0 012-2z"
            />
          </svg>
          <p className="text-sm">
            {cameraOnline ? "جارٍ تحميل الفيديو..." : "لا يوجد بث مباشر"}
          </p>
        </div>
      )}

      {/* شارة LIVE */}
      {cameraOnline && frameUrl && (
        <div className="absolute top-3 right-3 flex items-center gap-1.5 bg-red-600/90 text-white text-xs font-bold px-2.5 py-1 rounded-full shadow">
          <span className="w-2 h-2 rounded-full bg-white animate-pulse inline-block" />
          LIVE
        </div>
      )}

      {/* طبقة عدم اتصال */}
      {!cameraOnline && (
        <div className="absolute inset-0 flex items-center justify-center bg-gray-950/70">
          <span className="text-gray-400 text-sm font-medium tracking-wide">
            الكاميرا غير متصلة
          </span>
        </div>
      )}
    </div>
  );
}
