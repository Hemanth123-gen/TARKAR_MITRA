"use client";
import Icon from "@/components/site/Icon";
import { useSite } from "@/lib/site-text";

const APK = "/download/takrar-mitra.apk"; // signed Android app (opens this same website); the QR code points to it

/** Install the Android app: a download button, and a QR code for people reading this on a computer. */
export default function GetApp() {
  const { s } = useSite();
  return (
    <section className="getapp" id="get-app" aria-labelledby="get-app-title">
      <div className="w">
        <div>
          <p className="ey">{s("getN")}</p>
          <h2 id="get-app-title">{s("getH")}</h2>
          <p className="lead">{s("getP")}</p>
          <a className="bt big" href={APK} download><Icon name="dl" /><span>{s("getB")}</span></a>
          <p className="note">{s("getNote")}</p>
        </div>
        <figure>
          {/* eslint-disable-next-line @next/next/no-img-element -- a fixed, local PNG; no resizing needed */}
          <img src="/download/qr.png" width={330} height={330} alt={s("getQ")} />
          <figcaption>{s("getQ")}</figcaption>
        </figure>
      </div>
    </section>
  );
}
