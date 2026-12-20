import Script from "next/script";
import type { Metadata, Viewport } from "next";
import "@fontsource-variable/manrope";
import "@fontsource-variable/lora/wght-italic.css";
import "react-image-crop/dist/ReactCrop.css";
import "../styles/main.css";
import "../public/illustrations/campus.css";
import "../public/illustrations/mobile.css";
import "../styles/teacher.css";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#f8faf7",
};
export const metadata: Metadata = {
  title: "Payda — Öğrenme atölyesi",
  description: "Ders seç, kendi notlarınla çalış veya sınıf etkinliğine katıl.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="tr">
      <head>
        <link rel="preload" href="/illustrations/dersler.webp" as="image" />
      </head>
      <body>
        {children}
        <Script src="/illustrations/scenes.js" strategy="afterInteractive" />
      </body>
    </html>
  );
}
