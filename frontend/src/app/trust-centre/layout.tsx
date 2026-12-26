import type { Metadata } from "next";
import type { ReactNode } from "react";
import StaffShell from "@/components/shared/StaffShell";

export const metadata: Metadata = { title: "Trust & Scale Centre" };

export default function TrustLayout({ children }: { children: ReactNode }) {
  return <StaffShell allowAnonymous>{children}</StaffShell>;
}
