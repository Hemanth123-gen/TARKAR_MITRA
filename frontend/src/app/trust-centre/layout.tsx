import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Suspense } from "react";
import StaffLogin from "@/components/officer/StaffLogin";
import StaffShell from "@/components/shared/StaffShell";

export const metadata: Metadata = { title: "Trust & Scale Centre", robots: { index: false, follow: false } };

export default function TrustLayout({ children }: { children: ReactNode }) {
  // administrator only: anyone else gets the administrator sign-in here
  return <StaffShell roles={["ADMIN"]} signIn={<Suspense><StaffLogin portal="admin" /></Suspense>}>{children}</StaffShell>;
}
