"use client";
import { useRouter } from "next/navigation";
import CitizenAuthForm from "@/components/citizen/CitizenAuthForm";
import OfficerPhoto from "@/components/site/OfficerPhoto";
import { useSite } from "@/lib/site-text";

export default function CitizenLogin() {
  const { s } = useSite();
  const router = useRouter();
  return (
    <section className="login" id="login">
      <div className="w">
        <div className="lt"><h2>{s("lh")}</h2><p>{s("ep")}</p></div>
        <div className="lc"><OfficerPhoto frame={false} /><CitizenAuthForm first onDone={() => router.push("/citizen")} /></div>
      </div>
      <div className="town" aria-hidden="true" />
    </section>
  );
}
