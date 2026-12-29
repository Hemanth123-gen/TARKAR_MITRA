import type { Metadata } from "next";
import type { ReactNode } from "react";
import CitizenDashboard from "@/components/citizen/CitizenDashboard";

export const metadata: Metadata = { title: "My account", robots: { index: false, follow: false } };

export default function CitizenDashboardLayout({ children }: { children: ReactNode }) {
  return <CitizenDashboard>{children}</CitizenDashboard>;
}
