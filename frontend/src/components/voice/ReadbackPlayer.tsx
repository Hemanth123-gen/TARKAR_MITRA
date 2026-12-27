"use client";
import { useEffect, useMemo, useRef } from "react";
import { useI18n } from "@/hooks/useI18n";
import type { VoiceExtras } from "@/types/api";

/** Only play audio from our own origin (relative URL or same host). */
function sameOrigin(url: string): string | null {
  try {
    const u = new URL(url, window.location.href);
    return u.origin === window.location.origin ? u.href : null;
  } catch {
    return null;
  }
}

const B64 = /^[A-Za-z0-9+/]+={0,2}$/;

/**
 * Reads the voice draft aloud once when the review screen opens (the citizen just spoke, so the browser allows
 * sound), with a "Listen again" button. Text is shown too, for citizens who cannot hear well.
 */
export default function ReadbackPlayer({ readback }: { readback: NonNullable<VoiceExtras["readback"]> }) {
  const { t } = useI18n();
  const audio = useRef<HTMLAudioElement | null>(null);
  const src = useMemo(() => {
    if (readback.audio_b64 && B64.test(readback.audio_b64)) return `data:audio/wav;base64,${readback.audio_b64}`;
    return readback.fallback_url ? sameOrigin(readback.fallback_url) : null;
  }, [readback]);

  useEffect(() => {
    if (src) {
      const a = new Audio(src);
      audio.current = a;
      a.play().catch(() => {}); // autoplay refused: the button still works
    }
    return () => {
      audio.current?.pause();
      audio.current = null;
    };
  }, [src]);

  function again() {
    if (!src) return;
    audio.current?.pause();
    const a = new Audio(src);
    audio.current = a;
    a.play().catch(() => {});
  }

  return (
    <div className="card flex items-start gap-3" aria-live="polite">
      <p className="flex-1 text-sm text-slate-700">{readback.text}</p>
      {src && (
        <button type="button" className="btn-ghost btn-sm shrink-0" onClick={again}>
          🔊 {t.listenAgain}
        </button>
      )}
    </div>
  );
}
