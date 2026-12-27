"use client";
import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import { homeText } from "@/lib/home-text";

const Img = ({ k, className }: { k: string; className: string }) => (
  // eslint-disable-next-line @next/next/no-img-element -- small static pictures, already the right size
  <img src={`/home/${k}.jpg`} alt="" loading="lazy" className={className} />
);

/** Everything about the service, in coloured sections, below the story. */
export default function HomeInfo() {
  const { lang, t } = useI18n();
  const w = homeText(lang);
  const h2 = "text-3xl font-semibold leading-tight sm:text-5xl sm:leading-tight";
  const wrap = "mx-auto w-full max-w-6xl px-4 py-14 sm:px-6 sm:py-20";
  const facts: [string, string, string][] = [
    ["3", w("languages, and you can mix them"), "bg-[#a11d57] text-white"], ["30", w("types of problem understood"), "bg-[#0b3537] text-white"],
    ["20", w("departments connected"), "bg-white"], ["16", w("talukas in Nanded district"), "bg-[#d8432f] text-white"],
  ];
  const problems: [string, string, string][] = [
    ["pothole", w("Broken road"), w("5 days")], ["drain", w("Blocked drain"), w("2 days")], ["pump", w("Water"), w("2 to 5 days")],
    ["light", w("Street light"), w("5 days")], ["garbage", w("Garbage"), w("2 to 4 days")], ["safety", w("Safety"), w("1 day")],
  ];
  const steps: [string, string][] = [
    [w("You speak"), w("Say the problem and the place. If something is missing, we ask one short question.")],
    [w("It reaches the right office"), w("AI listens and understands. Fixed rules choose the department and the deadline.")],
    [w("You confirm the repair"), w("The complaint closes only after you say it is fixed. If not, it opens again.")],
  ];
  const safe: [string, string][] = [
    [w("Private by default"), w("For women’s safety, child safety and threats, your name and phone number stay hidden.")],
    [w("AI never decides"), w("It cannot reject or close these cases. An officer reads every one.")],
    [w("Unsure means human"), w("If the AI is less than 80% sure about any complaint, an officer checks it.")],
  ];
  const questions: [string, string][] = [
    [w("Do I need an account?"), w("No. You get a complaint number and a 6 digit PIN. Use them to track it any time.")],
    [w("Can I mix Marathi, Hindi and English?"), w("Yes. Speak the way you speak at home.")],
    [w("What if I cannot speak right now?"), w("Type your complaint in the same screen.")],
    [w("What if nobody fixes it in time?"), w("The officer gets a warning first. When the time is over, the admin sees it as late.")],
    [w("Who can see my phone number?"), w("Officers see only part of your number. In sensitive cases it stays hidden.")],
    [w("What if they say fixed, but it is not?"), w("Press “No, not yet”. The complaint opens again and goes back to the officer.")],
  ];
  return (
    <div id="about">
      <section className="bg-saffron-500">
        <div className={wrap}>
          <h2 className={h2}>{w("All about Takrar Mitra")}</h2>
          <p className="mt-3 text-lg">{t.tagline}</p>
          <div className="mt-8 grid gap-4 sm:grid-cols-3">
            {([["/chat", t.fileComplaint, t.fileComplaintHint], ["/tracking", t.trackComplaint, t.trackComplaintHint],
              ["/my-complaints", t.myComplaints, t.myComplaintsHint]] as const).map(([href, a, b], i) => (
              <Link key={href} href={href} className={`rounded-3xl p-6 no-underline transition-transform hover:-translate-y-1 ${i ? "bg-white text-ink" : "bg-brand-600 text-white"}`}>
                <span className="block text-xl font-bold">{a}</span><span className="mt-1 block">{b}</span>
              </Link>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
            {facts.map(([n, s, c]) => (
              <div key={n} className={`rounded-3xl p-6 ${c}`}><b className="block text-5xl font-semibold">{n}</b><span className="mt-2 block">{s}</span></div>
            ))}
          </div>
        </div>
      </section>
      <section className="bg-saffron-50">
        <div className={wrap}>
          <h2 className={h2}>{w("What is wrong near you?")}</h2>
          <p className="mt-3 text-lg text-muted">{w("Every problem has a fixed time limit, so you know when to expect the repair.")}</p>
          <div className="mt-8 grid grid-cols-2 gap-4 lg:grid-cols-3">
            {problems.map(([k, a, b]) => (
              <figure key={k} className="overflow-hidden rounded-3xl bg-white">
                <Img k={k} className="h-36 w-full object-cover sm:h-56" />
                <figcaption className="flex flex-wrap justify-between gap-x-3 p-4 font-semibold"><span>{a}</span><span className="text-brand-600">{b}</span></figcaption>
              </figure>
            ))}
          </div>
        </div>
      </section>
      <section className="bg-[#0b3537] text-white" id="how">
        <div className={wrap}>
          <h2 className={h2}>{w("Three steps, and you have the last word")}</h2>
          <ol className="mt-8 grid gap-4 lg:grid-cols-3">
            {steps.map(([a, b], i) => (
              <li key={a} className="rounded-3xl bg-[#14494b] p-6">
                <span className="grid h-12 w-12 place-items-center rounded-2xl bg-saffron-500 text-xl font-bold text-ink" aria-hidden="true">{i + 1}</span>
                <h3 className="mt-4 text-xl font-semibold">{a}</h3><p className="mt-1">{b}</p>
              </li>
            ))}
          </ol>
          <p className="mt-6 text-lg font-semibold text-saffron-500">{t.neverRejected}</p>
        </div>
      </section>
      <section className="bg-[#f8e0e9]">
        <div className={`${wrap} grid items-center gap-8 lg:grid-cols-2`}>
          <Img k="light" className="h-72 w-full rounded-3xl object-cover lg:h-[28rem]" />
          <div className="space-y-5">
            <h2 className={h2}>{w("Some complaints go only to a person")}</h2>
            {safe.map(([a, b]) => <div key={a}><h3 className="text-xl font-semibold">{a}</h3><p>{b}</p></div>)}
          </div>
        </div>
      </section>
      <section className="bg-white" id="questions">
        <div className={wrap}>
          <h2 className={h2}>{w("Questions people ask")}</h2>
          <dl className="mt-8 grid gap-x-10 gap-y-6 lg:grid-cols-2">
            {questions.map(([a, b]) => <div key={a}><dt className="text-xl font-semibold">{a}</dt><dd className="mt-1 text-muted">{b}</dd></div>)}
          </dl>
        </div>
      </section>
      <section className="bg-brand-600 text-white">
        <div className={`${wrap} grid items-center gap-8 lg:grid-cols-2`}>
          <div>
            <h2 className={h2}>{w("Tell us what is broken")}</h2>
            <p className="mt-3 text-lg">{w("Speak now. We ask only for what is missing.")}</p>
            <Link href="/chat" className="btn mt-6 bg-saffron-500 text-lg text-ink">{w("Speak a complaint")}</Link>
          </div>
          <Img k="village" className="h-64 w-full rounded-3xl object-cover" />
        </div>
      </section>
    </div>
  );
}
