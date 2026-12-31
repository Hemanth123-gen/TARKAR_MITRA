import type { Metadata } from "next";
import { Suspense } from "react";
import StaffLogin from "@/components/officer/StaffLogin";

// Officer sign-in: takrarmitra.duckdns.org/officer (the older /login address shows the same page). Admin: /admin.
export const metadata: Metadata = { title: "Officer sign in", robots: { index: false, follow: false } };

export default function OfficerLoginPage() {
  return (
    <Suspense>
      <StaffLogin portal="officer" />
    </Suspense>
  );
}
