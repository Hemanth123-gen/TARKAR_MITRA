"use client";
import { useI18n } from "@/hooks/useI18n";
import { STATUS_LABELS } from "@/lib/i18n";
import { useStaffText } from "@/lib/staff-text";

const COLORS: Record<string, string> = {
  SUBMITTED: "bg-gray-100 text-gray-900 border-gray-400",
  ROUTED: "bg-blue-50 text-blue-900 border-blue-300",
  HUMAN_REVIEW: "bg-saffron-50 text-saffron-700 border-saffron-700",
  ASSIGNED: "bg-indigo-50 text-indigo-900 border-indigo-300",
  IN_PROGRESS: "bg-blue-50 text-blue-900 border-blue-300",
  RESOLVED: "bg-brand-50 text-brand-800 border-brand-600",
  CLOSED: "bg-gray-100 text-gray-900 border-gray-400",
  REOPENED: "bg-red-50 text-red-900 border-red-300",
};

/** Staff label in the staff screen language (own component, so citizen pages never use the staff hook). */
function StaffStatus({ status }: { status: string }) {
  const { x } = useStaffText();
  return <>{x(status.replace(/_/g, " "))}</>;
}

/** Status in the citizen's language (citizen pages) or English + code (staff pages). */
export default function StatusBadge({ status, staff = false }: { status: string; staff?: boolean }) {
  const { lang } = useI18n();
  const label = staff ? <StaffStatus status={status} /> : STATUS_LABELS[lang][status] ?? status;
  return (
    <span className={`inline-block rounded-md border px-2 py-0.5 text-sm font-semibold whitespace-nowrap ${COLORS[status] ?? COLORS.SUBMITTED}`}>
      {label}
    </span>
  );
}
