export default function AuthLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="relative min-h-screen flex flex-col bg-[#f3f3f3] text-[#0a0a0a] overflow-hidden">
      <header className="relative z-10 bg-[#154273] text-white">
        <div className="mx-auto max-w-5xl px-4 sm:px-6 h-14 sm:h-16 flex items-center gap-3">
          <img
            src="/Emblem_of_Uzbekistan.svg"
            alt="O'zbekiston Respublikasi gerbi"
            className="h-9 sm:h-11 w-auto shrink-0 select-none"
            draggable={false}
          />
          <div className="leading-tight min-w-0">
            <div className="text-[10px] sm:text-[11px] uppercase tracking-[0.18em] text-white/80 truncate">
              O&apos;zbekiston Respublikasi
            </div>
            <div className="text-xs sm:text-sm font-semibold tracking-wide truncate">
              Toshkent Viloyati Hokimligi
            </div>
          </div>
        </div>
      </header>

      <div className="relative z-10 h-1 bg-[#01689b]" aria-hidden />

      <main className="relative z-10 flex-1 flex items-start justify-center px-4 py-10 sm:py-16">
        <img
          src="/Hokimiyat.svg"
          alt=""
          aria-hidden
          draggable={false}
          className="pointer-events-none select-none absolute bottom-0 left-1/2 -translate-x-1/2 w-[min(1400px,140vw)] sm:w-[min(1200px,100vw)] h-[20vh] object-contain object-bottom opacity-[0.18] -z-10"
        />
        <div className="relative w-full max-w-md">{children}</div>
      </main>

      <footer className="relative z-10 border-t border-[#d8d8d8] bg-white/90 backdrop-blur-sm">
        <div className="mx-auto max-w-5xl px-4 sm:px-6 py-4 flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-6 text-xs text-[#535353]">
          <span>© {new Date().getFullYear()} Kotibyat — Rasmiy tizim</span>
          <span className="hidden sm:inline text-[#bdbdbd]">|</span>
          <span>Faqat ruxsat etilgan foydalanuvchilar uchun</span>
        </div>
      </footer>
    </div>
  );
}
