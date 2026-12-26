"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { useMe } from "@/hooks/useMe";
import type { Me, Role } from "@/types/api";

export default function RoleGate({ roles, children }: { roles: Role[]; children: (me: Me) => ReactNode }) {
  const me = useMe();
  if (!me) return null;
  if (!roles.includes(me.role)) {
    return (
      <div role="alert" className="card">
        <h1 className="text-xl font-bold">Not available for your role</h1>
        <p className="mt-2">This page is for: {roles.join(", ").replace(/_/g, " ").toLowerCase()}.</p>
        <Link href="/dashboard" className="btn-primary mt-4">Go to dashboard</Link>
      </div>
    );
  }
  return <>{children(me)}</>;
}
