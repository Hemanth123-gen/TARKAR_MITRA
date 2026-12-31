import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Suspense } from "react";
import StaffLogin from "@/components/officer/StaffLogin";
import StaffShell from "@/components/shared/StaffShell";

export const metadata: Metadata = { title: "Admin", robots: { index: false, follow: false } };

export default function AdminLayout({ children }: { children: ReactNode }) {
  // takrarmitra.duckdns.org/admin: the admin signs in right here (admin account only).
  return <StaffShell roles={["ADMIN"]} signIn={<Suspense><StaffLogin portal="admin" /></Suspense>}>{children}</StaffShell>;
}
