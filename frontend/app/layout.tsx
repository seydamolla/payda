import type { Metadata, Viewport } from "next";
import "@fontsource-variable/manrope";
import "react-image-crop/dist/ReactCrop.css";
import "../styles/main.css";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#f5f9fa",
};
export const metadata: Metadata = {
  title: "PAYDA — Öğretmen çalışma alanı",
  description: "Fotoğraf, PDF ve metinlerden ders kaynağı hazırlayın.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="tr">
      <body>{children}</body>
    </html>
  );
}
