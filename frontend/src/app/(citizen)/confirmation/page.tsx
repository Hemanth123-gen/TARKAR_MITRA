"use client";
import Link from "next/link";
import CopyButton from "@/components/shared/CopyButton";
import StatusBadge from "@/components/shared/StatusBadge";
import { useFlowCreated } from "@/hooks/useFlow";
import { useI18n } from "@/hooks/useI18n";
import { fmt } from "@/lib/i18n";
import { trackingPath } from "@/utils/format";

function TicketCard({ title, id, status, department, category, link, t }: {
  title: string; id: string; status?: string; department?: string | null; category?: string | null;
  link: string | null; t: ReturnType<typeof useI18n>["t"];
}) {
  const path = trackingPath(link);
  return (
    <div className="card space-y-2">
      <p className="text-sm font-semibold uppercase tracking-wide text-muted">{title}</p>
      <p className="text-lg">
        {t.ticketNumber}: <strong className="font-mono text-2xl">{id}</strong>
      </p>
      {status && <p>{t.status}: <StatusBadge status={status} /></p>}
      {category && <p>{t.category}: <span lang="en">{category}</span></p>}
      {department && <p>{t.department}: <span lang="en">{department}</span></p>}
      {link && (
        <div className="space-y-2">
          <p className="font-semibold">{t.trackingLink}</p>
          <p className="break-all rounded bg-gray-50 p-2 font-mono text-sm">{link}</p>
          <div className="flex flex-wrap gap-2">
            <CopyButton value={link} label={t.copy} doneLabel={t.copied} />
            {path && <Link href={path} className="btn-primary btn-sm">{t.openTracking}</Link>}
          </div>
        </div>
      )}
    </div>
  );
}

export default function ConfirmationPage() {
  const { t } = useI18n();
  const created = useFlowCreated();
  if (!created) {
    return (
      <div className="card space-y-3">
        <p>{t.errNotFound}</p>
        <Link href="/" className="btn-primary">{t.home}</Link>
      </div>
    );
  }
  const total = 1 + created.linked_parts.length;
  return (
    <div className="space-y-5">
      <div role="status" className="rounded-xl border-2 border-brand-600 bg-brand-50 p-5">
        <h1 className="text-2xl font-bold text-brand-800">✓ {t.thankYou}</h1>
        {total > 1 && <p className="mt-2 text-lg font-semibold">{fmt(t.splitInto, { n: total })}</p>}
        <p className="mt-2">{created.status === "HUMAN_REVIEW" ? t.msgReview : created.status === "SUBMITTED" ? t.msgReceived : t.msgSent}</p>
      </div>
      {created.backup_pin && (
        <div className="rounded-xl border-2 border-saffron-700 bg-saffron-50 p-4">
          <p className="font-semibold">{t.backupPin}</p>
          <p className="font-mono text-3xl tracking-widest">{created.backup_pin}</p>
          <p className="text-sm">{t.backupPinNote}</p>
        </div>
      )}
      <p className="text-sm text-muted">{t.keepLink}</p>
      <TicketCard title={total > 1 ? t.mainTicket : t.ticketNumber} id={created.grievance_id}
                  status={created.status} link={created.tracking_link} t={t} />
      {created.linked_parts.map((p) => (
        <TicketCard key={p.grievance_id} title={t.linkedTicket} id={p.grievance_id} category={p.category}
                    department={p.department} link={p.tracking_link} t={t} />
      ))}
      <Link href="/chat" className="btn-secondary">{t.fileAnother}</Link>
    </div>
  );
}
