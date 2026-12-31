import type { Metadata } from "next";
import type { ReactNode } from "react";
import StaffShell from "@/components/shared/StaffShell";

export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function OfficerLayout({ children }: { children: ReactNode }) {
  return <StaffShell>{children}</StaffShell>;
}
