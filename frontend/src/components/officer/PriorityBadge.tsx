"use client";
import { useStaffText } from "@/lib/staff-text";

const COLORS: Record<string, string> = {
  CRITICAL: "bg-red-700 text-white border-red-800",
  HIGH: "bg-red-50 text-red-900 border-red-300",
  MEDIUM: "bg-saffron-50 text-saffron-700 border-saffron-700",
  LOW: "bg-gray-100 text-gray-900 border-gray-400",
};

export default function PriorityBadge({ priority }: { priority: string }) {
  const { x } = useStaffText();
  return (
    <span className={`inline-block rounded-md border px-2 py-0.5 text-xs font-bold ${COLORS[priority] ?? COLORS.LOW}`}>
      {x(priority)}
    </span>
  );
}
