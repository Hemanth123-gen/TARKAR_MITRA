"use client";
import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";

export default function TrackHeading({ invalid = false }: { invalid?: boolean }) {
  const { t } = useI18n();
  if (invalid) {
    return (
      <div role="alert" className="card space-y-3">
        <p>{t.linkInvalid}</p>
        <Link href="/tracking" className="btn-primary">{t.trackTitle}</Link>
      </div>
    );
  }
  return <h1 className="text-2xl font-bold text-brand-800">{t.trackTitle}</h1>;
}
