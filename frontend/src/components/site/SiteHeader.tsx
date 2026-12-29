"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Icon from "@/components/site/Icon";
import Logo from "@/components/shared/Logo";
import { useCitizen } from "@/hooks/useCitizen";
import { useI18n } from "@/hooks/useI18n";
import { LANGS } from "@/lib/i18n";
import { useSite } from "@/lib/site-text";
import { signOutCitizen } from "@/lib/citizen-store";

function LanguageMenu() {
  const { lang, setLang } = useI18n();
  const { s } = useSite();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  const close = () => {
    setOpen(false);
    button.current?.focus();
  };
  return (
    <div className="lm" ref={box} onKeyDown={(e) => { if (e.key === "Escape" && open) close(); }}>
      <button ref={button} className="lb" type="button" aria-haspopup="true" aria-expanded={open} aria-label={s("langs")} onClick={() => setOpen(!open)}>
        <Icon name="globe" /><span>{s("langs")}</span><Icon name="chev" />
      </button>
      {open && (
        <ul>
          {LANGS.map((l) => (
            <li key={l.code}>
              <button type="button" lang={l.code} aria-current={l.code === lang ? "true" : undefined} onClick={() => { setLang(l.code); close(); }}>
                {l.label}{l.code === lang && <Icon name="ok" />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function SiteHeader() {
  const { s, t } = useSite();
  const home = usePathname() === "/";
  const router = useRouter();
  const loggedIn = useCitizen().status === "ready"; // also after a reload: restored from the 30-day cookie
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  const logout = async () => { await signOutCitizen(); router.push("/"); };
  return (
    <header className={`hd${open ? " open" : ""}`}>
      <div className="hr w">
        <nav className="l" aria-label={s("menu")} onClick={close}>
          {home ? <><a href="#problem">{s("nNum")}</a><a href="#why">{s("nWhy")}</a><a href="#app">{s("nApp")}</a></>
            : <><Link href="/chat">{s("off")}</Link><Link href="/citizen/complaints">{s("nMine")}</Link></>}
          <Link href="/tracking">{t.track}</Link>
          {/* the buttons on the right are hidden on small phones: the menu carries them there */}
          {loggedIn ? <><Link className="sm" href="/citizen">{s("acc")}</Link><button className="sm" type="button" onClick={() => void logout()}>{s("out")}</button></>
            : <Link className="sm" href="/#login">{s("login")}</Link>}
        </nav>
        <Link className="logo" href="/"><Logo /><span>{s("name")}</span></Link>
        <div className="r">
          <LanguageMenu />
          {loggedIn && <Link className="bt" href="/citizen"><Icon name="user" /><span>{s("acc")}</span></Link>}
          {loggedIn && (
            <button className="bt gh" type="button" onClick={() => void logout()}><Icon name="out" /><span>{s("out")}</span></button>
          )}
          {!loggedIn && <Link className="bt" href="/#login"><Icon name="user" /><span>{s("login")}</span></Link>}
          <button className="mb" type="button" aria-label={s("menu")} aria-expanded={open} onClick={() => setOpen(!open)}><Icon name={open ? "cross" : "menu"} /></button>
        </div>
      </div>
    </header>
  );
}
