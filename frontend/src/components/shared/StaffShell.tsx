"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import Logo from "@/components/shared/Logo";
import Spinner from "@/components/shared/Spinner";
import Icon, { type IconName } from "@/components/site/Icon";
import { useDepartmentName } from "@/hooks/useDepartmentName";
import { useSiteLinks } from "@/hooks/useSiteLinks";
import { useStaff } from "@/hooks/useStaff";
import { STAFF_LANGS, useStaffText, type X } from "@/lib/staff-text";
import { signOutStaff } from "@/lib/staff-store";
import type { Me, Role } from "@/types/api";

type Group = "Work" | "Administration" | "System";
interface NavItem {
  href: string;
  label: string;
  icon: IconName;
  group: Group;
  roles: Role[];
}

const CASE: Role[] = ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"];
const EVERY: Role[] = ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN"];
export const NAV: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: "grid", group: "Work", roles: EVERY },
  { href: "/sensitive-queue", label: "Sensitive queue", icon: "lock", group: "Work", roles: ["SENSITIVE_OFFICER"] },
  { href: "/visit-plan", label: "Visit plan", icon: "map", group: "Work", roles: ["OFFICER"] },
  { href: "/complaints", label: "Complaints", icon: "list", group: "Work", roles: EVERY },
  { href: "/assignments", label: "Assignments", icon: "people", group: "Work", roles: CASE },
  { href: "/duplicates", label: "Duplicates", icon: "copy", group: "Work", roles: CASE },
  { href: "/sla-alerts", label: "SLA alerts", icon: "clock", group: "Work", roles: CASE },
  { href: "/disputes", label: "Disputes", icon: "flag", group: "Work", roles: CASE },
  { href: "/tasks", label: "Linked tasks", icon: "people", group: "Work", roles: CASE },
  { href: "/recurring", label: "Recurring problems", icon: "map", group: "Work", roles: ["OFFICER", "SUPERVISOR"] },
  { href: "/escalations", label: "Escalated to you", icon: "warn", group: "Work", roles: ["SUPERVISOR"] },
  { href: "/evidence-review", label: "Photo review", icon: "ok", group: "Work", roles: ["SUPERVISOR"] },
  { href: "/admin/categories", label: "Categories", icon: "tag", group: "Administration", roles: ["ADMIN"] },
  { href: "/admin/departments", label: "Departments", icon: "building", group: "Administration", roles: ["ADMIN"] },
  { href: "/admin/policies", label: "Policies", icon: "scale", group: "Administration", roles: ["ADMIN"] },
  { href: "/admin/policy-updates", label: "Policy updates", icon: "paper", group: "Administration", roles: ["ADMIN"] },
  { href: "/admin/feature-flags", label: "Feature flags & demo", icon: "toggle", group: "Administration", roles: ["ADMIN"] },
  { href: "/trust-centre", label: "Trust & Scale Centre", icon: "shield", group: "System", roles: ["ADMIN"] },
];
const GROUPS: Group[] = ["Work", "Administration", "System"];

const ROLE_LABEL: Record<Role, string> = {
  OFFICER: "Officer", SENSITIVE_OFFICER: "Sensitive-case officer", SUPERVISOR: "Supervisor", ADMIN: "Administrator",
  AI_SYSTEM: "AI system",
};

/** Officers work in peacock green, admins and supervisors in wine, so nobody mixes up the two. */
const themeOf = (me: Me | null) => (me && (me.role === "ADMIN" || me.role === "SUPERVISOR") ? "theme-admin" : "theme-officer");
const isActive = (pathname: string, href: string) => pathname === href || pathname.startsWith(`${href}/`);

/** The language switch: one language for the whole staff screen. */
function LanguagePicker({ x }: { x: X }) {
  const { lang, setLang } = useStaffText();
  return (
    <div className="sx-lang">
      <p id="sx-lang-t"><Icon name="globe" />{x("Language")}</p>
      <div role="radiogroup" aria-labelledby="sx-lang-t">
        {STAFF_LANGS.map((l) => (
          <button key={l.code} type="button" role="radio" aria-checked={lang === l.code} lang={l.code}
                  className={lang === l.code ? "on" : ""} onClick={() => setLang(l.code)}>{l.label}</button>
        ))}
      </div>
    </div>
  );
}

/** Left sidebar: closed by default, opened by the menu icon at the top-left. Esc, the backdrop or a link closes it. */
function Sidebar({ me, open, onClose, x }: { me: Me; open: boolean; onClose(): void; x: X }) {
  const pathname = usePathname();
  const router = useRouter();
  const links = useSiteLinks();
  const dept = useDepartmentName(me.department_id);
  const panel = useRef<HTMLElement>(null);
  const items = NAV.filter((n) => n.roles.includes(me.role));

  useEffect(() => {
    if (!open) return;
    const box = panel.current;
    box?.querySelector<HTMLElement>("[data-first]")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
      if (e.key !== "Tab" || !box) return;
      const f = [...box.querySelectorAll<HTMLElement>("a[href], button:not([disabled])")];
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = overflow; };
  }, [open, onClose]);

  return (
    <>
      <div className={`sx-backdrop${open ? " on" : ""}`} aria-hidden="true" onClick={onClose} />
      <aside id="staff-sidebar" ref={panel} className={`sx-side${open ? " on" : ""}`} role="dialog" aria-modal="true"
             aria-label={x("Main menu")} aria-hidden={!open} inert={!open}>
        <div className="sx-side-top">
          <Link href="/dashboard" className="sx-brand" onClick={onClose}>
            <Logo size={32} light />
            <span><b>Takrar Mitra</b><small>{themeOf(me) === "theme-admin" ? x("District admin") : x("Officer workspace")}</small></span>
          </Link>
          <button type="button" className="sx-icon" data-first aria-label={x("Close menu")} onClick={onClose}><Icon name="cross" /></button>
        </div>

        <div className="sx-who">
          <span className="sx-avatar" aria-hidden="true"><Icon name="user" /></span>
          <span><b>{x(ROLE_LABEL[me.role])}</b>{me.department_id && <small>{dept}</small>}</span>
        </div>

        <nav aria-label={x("Main menu")} className="sx-nav">
          {GROUPS.map((grp) => {
            const list = items.filter((n) => n.group === grp);
            if (!list.length) return null;
            return (
              <div key={grp}>
                <p className="sx-group">{x(grp)}</p>
                <ul>
                  {list.map((n) => {
                    const active = isActive(pathname, n.href);
                    return (
                      <li key={n.href}>
                        <Link href={n.href} aria-current={active ? "page" : undefined} className={active ? "on" : ""} onClick={onClose}>
                          <Icon name={n.icon} /><span>{x(n.label)}</span>
                        </Link>
                      </li>
                    );
                  })}
                  {grp === "System" && links.status && (
                    <li><a href={links.status} rel="noopener"><Icon name="pulse" /><span>{x("Status page")}</span></a></li>
                  )}
                </ul>
              </div>
            );
          })}
        </nav>

        <div className="sx-side-foot">
          <LanguagePicker x={x} />
          <button type="button" className="sx-out" onClick={async () => { onClose(); await signOutStaff(); router.push("/officer"); }}>
            <Icon name="out" />{x("Sign out")}
          </button>
        </div>
      </aside>
    </>
  );
}

function TopBar({ me, onMenu, menuOpen, x }: { me: Me | null; onMenu(): void; menuOpen: boolean; x: X }) {
  const pathname = usePathname();
  const dept = useDepartmentName(me?.department_id);
  const current = me ? NAV.find((n) => n.roles.includes(me.role) && isActive(pathname, n.href)) : undefined;
  return (
    <header className="sx-top">
      <div className="sx-top-in">
        {me && (
          <button type="button" className="sx-icon sx-burger" aria-label={x(menuOpen ? "Close menu" : "Open menu")}
                  aria-expanded={menuOpen} aria-controls="staff-sidebar" onClick={onMenu}>
            <Icon name="menu" />
          </button>
        )}
        <Link href={me ? "/dashboard" : "/"} className="sx-brand">
          <Logo size={30} light />
          <span><b>Takrar Mitra</b><small>{!me ? x("Staff") : themeOf(me) === "theme-admin" ? x("District admin") : x("Officer workspace")}</small></span>
        </Link>
        {current && <span className="sx-crumb" aria-hidden="true"><Icon name={current.icon} />{x(current.label)}</span>}
        <span className="sx-spacer" />
        {me && <span className="sx-chip">{x(ROLE_LABEL[me.role])}{me.department_id ? ` · ${dept}` : ""}</span>}
        {!me && !pathname.startsWith("/login") && !pathname.startsWith("/officer") && (
          <Link href={`/officer?next=${encodeURIComponent(pathname)}`} className="sx-signin">{x("Staff sign in")}</Link>
        )}
      </div>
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
  const { x } = useStaffText();
  const me = s.status === "ready" ? s.me : null;
  const [menu, setMenu] = useState(false);
  const top = useRef<HTMLDivElement>(null);
  const close = useCallback(() => {
    setMenu(false);
    top.current?.querySelector<HTMLElement>(".sx-burger")?.focus(); // focus goes back to the menu icon
  }, []);

  useEffect(() => {
    if (s.status === "anon" && !allowAnonymous && !signIn) router.replace(`/officer?next=${encodeURIComponent(pathname)}`);
  }, [s.status, allowAnonymous, router, pathname, signIn]);
  // /admin: signed out, or signed in with another role (e.g. an officer in the same browser) -> the admin sign-in
  if (signIn && (s.status === "anon" || (me && roles && !roles.includes(me.role)))) return <>{signIn}</>;

  let body: ReactNode;
  if (s.status === "unknown" || s.status === "loading") body = <Spinner label={x("Checking your session…")} />;
  else if (!me && !allowAnonymous) body = <Spinner label={x("Redirecting to sign in…")} />;
  else if (me && roles && !roles.includes(me.role)) {
    body = (
      <div role="alert" className="card">
        <h1 className="text-xl font-bold">{x("Not available for your role")}</h1>
        <p className="mt-2">{x("This page is for:")} {roles.map((r) => x(ROLE_LABEL[r])).join(", ")}.</p>
        <Link href="/dashboard" className="btn-primary mt-4">{x("Go to dashboard")}</Link>
      </div>
    );
  } else body = typeof children === "function" ? children(me) : children;

  return (
    <div className={`${themeOf(me)} staff flex min-h-dvh flex-col`}>
      <a href="#main" className="sr-only-focusable absolute left-2 top-2 z-50 rounded bg-white px-3 py-2 font-semibold">
        {x("Skip to main content")}
      </a>
      <div ref={top}><TopBar me={me} menuOpen={menu} onMenu={() => setMenu((o) => !o)} x={x} /></div>
      {me && <Sidebar me={me} open={menu} onClose={close} x={x} />}
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">{body}</main>
    </div>
  );
}
