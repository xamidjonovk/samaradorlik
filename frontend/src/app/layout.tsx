import type { Metadata, Viewport } from "next";
import { Poppins, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";

const poppins = Poppins({
  subsets: ["latin", "latin-ext"],
  weight: ["300", "400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

const geistMono = Geist_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Hokimiyat Samaradorlik Tizimi",
  description: "Toshkent viloyati hokimiyati topshiriqlar boshqaruvi",
};

// Separate export, per Next 15 — `metadata.viewport` is deprecated there and
// is dropped at build time. The Mini App runs inside Telegram's webview, where
// focusing an input zooms the whole app unless scaling is pinned, and
// `viewport-fit: cover` is what makes the safe-area insets resolve to non-zero.
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
  userScalable: false,
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="uz" suppressHydrationWarning className={`${poppins.variable} ${geistMono.variable}`}>
      <head>
        {/* Material Symbols Rounded — icons for the W5 meetings redesign */}
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          rel="preconnect"
          href="https://fonts.gstatic.com"
          crossOrigin="anonymous"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@24,400,0,0"
          rel="stylesheet"
        />
        {/*
          Telegram Mini App SDK. A plain blocking <script> in <head>, not
          next/script: it must define `window.Telegram.WebApp` before any
          client component's effect runs, otherwise the first render inside
          Telegram sees no runtime and falls through to the browser path.
          Harmless in an ordinary browser — it defines the object with an empty
          `initData`, which is exactly what `isMiniApp()` checks for.
        */}
        {/* eslint-disable-next-line @next/next/no-sync-scripts */}
        <script src="https://telegram.org/js/telegram-web-app.js" />
      </head>
      <body className="font-sans antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
