"use client";
import { useRouter } from "next/navigation";
import DetailsForm from "@/components/citizen/DetailsForm";
import Icon from "@/components/site/Icon";
import { useCitizen } from "@/hooks/useCitizen";
import { signOutCitizen } from "@/lib/citizen-store";
import { useSite } from "@/lib/site-text";

/** My details: edit name / age / gender / language; the number (masked); log out on this phone. */
export default function CitizenDetailsPage() {
  const { s } = useSite();
  const c = useCitizen();
  const router = useRouter();
  if (c.status !== "ready") return null;
  const me = c.me;
  return (
    <>
      <h1>{s("sDet")}</h1>
      <p className="lead">{s("detP")}</p>
      <div className="card2"><p className="gid">{me.name || me.username || "-"}</p>
        {me.username && <p className="sub">{s("unameL")}: <span lang="en">{me.username}</span></p>}
        <small>{s("mob")}</small><p className="gid">{me.mobile}</p><p className="sub">{s("stayP")}</p></div>
      <DetailsForm mode="edit" initial={{ name: me.name, email: me.email, age: me.age ?? undefined, gender: me.gender, language: me.language as "mr" | "hi" | "en" }} />
      <div className="card2">
        <h2 className="h3">{s("outH")}</h2><p className="sub">{s("outP")}</p>
        <button type="button" className="bt gh" onClick={async () => { await signOutCitizen(); router.push("/"); }}><Icon name="out" /><span>{s("out")}</span></button>
      </div>
    </>
  );
}
