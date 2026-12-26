"use client";
import { useEffect } from "react";

/** Registers /sw.js (app shell cache only) in production builds. */
export default function ServiceWorkerRegister() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
      /* PWA is optional; the site works without it */
    });
  }, []);
  return null;
}
