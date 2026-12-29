"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import Logo from "@/components/shared/Logo";
import Spinner from "@/components/shared/Spinner";
import { useDepartmentName } from "@/hooks/useDepartmentName";
import { useSiteLinks } from "@/hooks/useSiteLinks";
import { useStaff } from "@/hooks/useStaff";
import { signOutStaff } from "@/lib/staff-store";
import type { Me, Role } from "@/types/api";

interface NavItem {
  href: string;
  label: string;
  mr?: string;
  roles: Role[];
}

const CASE: Role[] = ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"];
export const NAV: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", mr: "डॅशबोर्ड", roles: ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN"] },
  { href: "/sensitive-queue", label: "Sensitive queue", mr: "संवेदनशील", roles: ["SENSITIVE_OFFICER"] },
  { href: "/visit-plan", label: "Visit plan", mr: "भेटीची योजना", roles: ["OFFICER"] },
  { href: "/complaints", label: "Complaints", mr: "तक्रारी", roles: ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN"] },
  { href: "/assignments", label: "Assignments", mr: "सोपवणी", roles: CASE },
  { href: "/duplicates", label: "Duplicates", mr: "दुहेरी", roles: CASE },
  { href: "/sla-alerts", label: "SLA alerts", mr: "SLA सूचना", roles: CASE },
  { href: "/disputes", label: "Disputes", mr: "आक्षेप", roles: CASE },
  { href: "/admin/categories", label: "Categories", roles: ["ADMIN"] },
  { href: "/admin/departments", label: "Departments", roles: ["ADMIN"] },
  { href: "/admin/policies", label: "Policies", roles: ["ADMIN"] },
  { href: "/admin/feature-flags", label: "Feature flags & demo", roles: ["ADMIN"] },
  { href: "/trust-centre", label: "Trust & Scale Centre", roles: ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN"] },
];

const ROLE_LABEL: Record<Role, string> = {
  OFFICER: "Officer", SENSITIVE_OFFICER: "Sensitive-case officer", SUPERVISOR: "Supervisor", ADMIN: "Administrator",
  AI_SYSTEM: "AI system",
};

/** Officers work in peacock green, admins and supervisors in wine, so nobody mixes up the two. */
const themeOf = (me: Me | null) => (me && (me.role === "ADMIN" || me.role === "SUPERVISOR") ? "theme-admin" : "theme-officer");

function Header({ me }: { me: Me | null }) {
  const pathname = usePathname();
  const router = useRouter();
  const links = useSiteLinks();
  const [open, setOpen] = useState(false);
  const dept = useDepartmentName(me?.department_id);
  const items = me ? NAV.filter((n) => n.roles.includes(me.role)) : [];
  return (
    <header className="bg-brand-800 text-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-2">
        <Link href={me ? "/dashboard" : "/"} className="flex min-h-11 items-center gap-2 no-underline">
          <Logo size={34} light />
          <span className="leading-tight">
            <span className="block font-bold text-white">Takrar Mitra · तक्रार मित्र</span>
            <span className="block text-xs text-white">{!me ? "Staff" : themeOf(me) === "theme-admin" ? "District admin · जिल्हा प्रशासन" : "Officer workspace · अधिकारी कक्ष"}</span>
          </span>
        </Link>
        <div className="flex items-center gap-2">
          {me && (
            <span className="rounded-md bg-brand-50 px-2 py-1 text-sm font-semibold text-brand-800">
              {ROLE_LABEL[me.role]}{me.department_id ? ` · ${dept}` : ""}
            </span>
          )}
          {me && (
            <button type="button" className="btn-secondary btn-sm whitespace-nowrap" onClick={async () => {
              await signOutStaff();
              router.push("/officer");
            }}>
              Sign out
            </button>
          )}
          {!me && !pathname.startsWith("/login") && !pathname.startsWith("/officer") && (
            <Link href={`/officer?next=${encodeURIComponent(pathname)}`} className="btn-primary btn-sm">Staff sign in</Link>
          )}
          {items.length > 0 && (
            <button type="button" className="btn-secondary btn-sm lg:hidden" aria-expanded={open}
                    aria-controls="staff-nav" onClick={() => setOpen((o) => !o)}>
              Menu
            </button>
          )}
        </div>
      </div>
      {items.length > 0 && (
        <nav id="staff-nav" aria-label="Staff" className={`${open ? "block" : "hidden"} border-t border-white/20 lg:block`}>
          <ul className="mx-auto flex max-w-7xl flex-col gap-1 px-4 py-1 lg:flex-row lg:flex-wrap lg:gap-0">
            {items.map((n) => {
              const active = pathname === n.href || pathname.startsWith(`${n.href}/`);
              return (
                <li key={n.href}>
                  <Link href={n.href} aria-current={active ? "page" : undefined} onClick={() => setOpen(false)}
                        className={`flex min-h-11 items-center rounded-md px-3 text-sm font-semibold lg:px-2 ${
                          active ? "bg-white text-brand-800" : "text-white hover:bg-brand-700"}`}>
                    {n.label}{n.mr ? <span className="ml-1 font-normal opacity-80">· {n.mr}</span> : null}
                  </Link>
                </li>
              );
            })}
            {links.status && (
              <li>
                <a href={links.status} rel="noopener" className="flex min-h-11 items-center rounded-md px-3 text-sm text-white underline lg:px-2">
                  Status page
                </a>
              </li>
            )}
          </ul>
        </nav>
      )}
    </header>
  );
}

/** Staff page frame + login guard + role check. The backend enforces access too (403/404 handled per page). */
export default function StaffShell({ children, roles, allowAnonymous = false, signIn }: {
  children: ReactNode | ((me: Me | null) => ReactNode);
  roles?: Role[];
  allowAnonymous?: boolean;
  /** Shown instead of redirecting to /officer when signed out (the /admin page signs in on its own address). */
  signIn?: ReactNode;
}) {
  const s = useStaff();
  const router = useRouter();
  const pathname = usePathname();
  const me = s.status === "ready" ? s.me : null;

  useEffect(() => {
    if (s.status === "anon" && !allowAnonymous && !signIn) router.replace(`/officer?next=${encodeURIComponent(pathname)}`);
  }, [s.status, allowAnonymous, router, pathname, signIn]);
  if (s.status === "anon" && signIn) return <>{signIn}</>;

  let body: ReactNode;
  if (s.status === "unknown" || s.status === "loading") body = <Spinner label="Checking your session…" />;
  else if (!me && !allowAnonymous) body = <Spinner label="Redirecting to sign in…" />;
  else if (me && roles && !roles.includes(me.role)) {
    body = (
      <div role="alert" className="card">
        <h1 className="text-xl font-bold">Not available for your role</h1>
        <p className="mt-2">This page is for: {roles.map((r) => ROLE_LABEL[r]).join(", ")}.</p>
        <Link href="/dashboard" className="btn-primary mt-4">Go to dashboard</Link>
      </div>
    );
  } else body = typeof children === "function" ? children(me) : children;

  return (
    <div className={`${themeOf(me)} flex min-h-dvh flex-col`}>
      <a href="#main" className="sr-only-focusable absolute left-2 top-2 z-50 rounded bg-white px-3 py-2 font-semibold">
        Skip to main content
      </a>
      <Header me={me} />
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">{body}</main>
      <footer className="bg-white px-4 py-3 text-center text-sm text-muted">
        AI-generated content is checked by officers · AI ने तयार केलेला मजकूर अधिकारी तपासतात ·{" "}
        <Link href="/privacy" className="text-brand-700 underline">Privacy notice</Link>
      </footer>
    </div>
  );
}
