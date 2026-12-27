"use client";
import Link from "next/link";
import CopyButton from "@/components/shared/CopyButton";
import { fmt } from "@/lib/i18n";
import { serviceName, useSite } from "@/lib/site-text";
import type { GrievanceCreated } from "@/types/api";
import { trackingPath } from "@/utils/format";

/** After sending: the complaint number, the private link, and the PIN (shown only this once). */
export default function Receipt({ created, onAgain }: { created: GrievanceCreated; onAgain(): void }) {
  const { s, t, lang } = useSite();
  const total = 1 + created.linked_parts.length;
  const link = (url: string | null) => {
    const path = trackingPath(url);
    return url && (
      <>
        <p className="lk">{url}</p>
        <div className="flex flex-wrap gap-2"><CopyButton value={url} label={t.copy} doneLabel={t.copied} />{path && <Link href={path} className="btn-primary btn-sm">{t.openTracking}</Link>}</div>
      </>
    );
  };
  return (
    <div className="grid gap-3" role="status">
      <header><h2 id="receipt-title" tabIndex={-1}>{t.thankYou}</h2></header>
      <div className="fd"><small>{total > 1 ? t.mainTicket : t.ticketNumber}</small><p className="gid">{created.grievance_id}</p></div>
      {total > 1 && <p className="font-semibold">{fmt(t.splitInto, { n: total })}</p>}
      {created.backup_pin && <div className="warn"><b>{t.backupPin}</b><p className="pin">{created.backup_pin}</p>{t.backupPinNote}</div>}
      {created.tracking_link && <p className="font-semibold">{t.trackingLink}</p>}
      {link(created.tracking_link)}
      <p className="note !mt-0">{t.keepLink}</p>
      {created.linked_parts.map((p) => (
        <div key={p.grievance_id} className="grid gap-2 border-t border-brand-100 pt-3">
          <div className="fd"><small>{t.linkedTicket}</small><p className="gid">{p.grievance_id}</p>{serviceName(lang, p.category)} · {serviceName(lang, p.department)}</div>
          {link(p.tracking_link)}
        </div>
      ))}
      <button type="button" className="bt gh" onClick={onAgain}>{s("again")}</button>
    </div>
  );
}
