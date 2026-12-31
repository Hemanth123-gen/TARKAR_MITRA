import type { Metadata } from "next";
import { Suspense } from "react";
import StaffLogin from "@/components/officer/StaffLogin";

export const metadata: Metadata = { title: "Staff sign in", robots: { index: false, follow: false } };

export default function LoginPage() {
  return (
    <Suspense>
      <StaffLogin portal="officer" />
    </Suspense>
  );
}
