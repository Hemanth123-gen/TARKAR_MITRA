import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import type { ReactNode } from "react";
import ServiceWorkerRegister from "@/components/shared/ServiceWorkerRegister";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Takrar Mitra — तक्रार मित्र", template: "%s · Takrar Mitra" },
  description: "Nanded district grievance redressal in Marathi, Hindi and English. नांदेड जिल्हा तक्रार निवारण.",
  applicationName: "Takrar Mitra",
  manifest: "/manifest.json",
  icons: {
    icon: [
      { url: "/icons/icon.svg", type: "image/svg+xml" },
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
    ],
    apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180" }],
  },
  appleWebApp: { capable: true, title: "Takrar Mitra", statusBarStyle: "default" },
  formatDetection: { telephone: false },
  referrer: "strict-origin-when-cross-origin",
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#f1eaf9",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Reading the request headers makes every page render per request, so Next.js can put the CSP nonce
  // (set in src/proxy.ts) on its own scripts.
  await headers();
  return (
    <html lang="mr" data-scroll-behavior="smooth">
      <body>
        {children}
        <ServiceWorkerRegister />
      </body>
    </html>
  );
}
