import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowRight, FolderOpen, Lock, Play, Trash2, Upload } from "lucide-react";
import { type DragEvent, useEffect, useMemo, useRef, useState } from "react";
import { api, type Evals, type Finding, type Info, type Source, type Space, type SpaceCard } from "./api";
import { BRAND } from "./brand";
import { Meter } from "./Meter";
import { num, STAGES, secs, tokens } from "./Run";
import { Footer, Header } from "./Shell";
import { readPrefs } from "./store";
import { clearSending, send } from "./upload";

gsap.registerPlugin(useGSAP, ScrollTrigger);

const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
export const jump = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: still() ? "auto" : "smooth" });
/** The closing button opens the same file picker as the one at the top. */
const PICK = "oddclause:pick";

export function Home() {
  const [info, setInfo] = useState<Info | null>(null);
  const [spaces, setSpaces] = useState<{ mine: SpaceCard[]; samples: SpaceCard[] }>({ mine: [], samples: [] });
  const [demo, setDemo] = useState<Space | null>(null);
  const [evals, setEvals] = useState<Evals | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    document.documentElement.dataset.theme = readPrefs().dark ? "dark" : "light";
    api.info().then(setInfo).catch(() => {});
    api.evals().then(setEvals).catch(() => {});
    api.spaces().then((x) => {
      setSpaces(x);
      const first = [...x.samples].sort((a, b) => b.open - a.open)[0];
      if (first) api.space(first.id).then(setDemo).catch(() => {});
    }).catch((e: Error) => setError(e.message));
  }, []);
  // Sections below load data after the first paint, so trigger positions are measured again once they settle.
  useEffect(() => { const t = window.setTimeout(() => ScrollTrigger.refresh(), 400); return () => window.clearTimeout(t); }, [demo, evals, spaces]);
  const remove = async (w: SpaceCard) => {
    if (!window.confirm(`Delete "${w.name}" and everything in it now?`)) return;
    await api.removeSpace(w.id).catch((e: Error) => setError(e.message));
    setSpaces((s) => ({ ...s, mine: s.mine.filter((x) => x.id !== w.id) }));
  };
  const found = useMemo(() => best(demo, 4), [demo]);
  return (
    <>
      <Header ruled><Meter a={info?.allowance} plain /></Header>
      <main className="land">
        <section className="part hero" data-copy="desk">
          <div className="part-in">
            <div className="pitch">
              <h1>Your documents should agree. {BRAND.name} finds where they don't.</h1>
              <p className="lead">Contracts, amendments, orders and invoices drift apart. {BRAND.name} reads the whole set, finds where amounts, dates and duties clash, and shows both original pages with the sentences marked.</p>
              <Drop info={info} demo={demo} />
              {error && <p className="error" role="alert">{error}</p>}
            </div>
            <Register space={demo} found={found} />
          </div>
        </section>

        {spaces.mine.length > 0 && (
          <section className="part mine" data-copy="white">
            <div className="part-in">
              <h2>Your documents</h2>
              <ul>{spaces.mine.map((w) => (
                <li key={w.id}>
                  <a href={`#/s/${w.id}`}><FolderOpen size={18} /><span><strong>{w.name}</strong><small>{w.documents} {w.documents === 1 ? "document" : "documents"}, {w.open} open {w.open === 1 ? "finding" : "findings"}, deleted {until(w.expires_at)}</small></span></a>
                  <button className="icon" onClick={() => remove(w)} aria-label={`Delete ${w.name}`}><Trash2 size={17} /></button>
                </li>
              ))}</ul>
            </div>
          </section>
        )}

        <Cases samples={spaces.samples} />
        <OnThePage space={demo} finding={found[0]} />
        <Pipeline demo={demo} info={info} />
        <Refusals />
        <Proof evals={evals} />
        <Abilities />
        <Stack />
        <section className="part closing" data-copy="pink">
          <div className="part-in">
            <h2>Try it on a set you know well</h2>
            <p>An agreement and its latest amendment is enough. In about a minute you will see whether they still match.</p>
            <button className="button big" onClick={() => window.dispatchEvent(new Event(PICK))}><Upload size={18} />Upload PDFs</button>
          </div>
        </section>
      </main>
      <Footer />
    </>
  );
}

function until(at: string | null): string {
  if (!at) return "later";
  const h = Math.max(0, Math.round((new Date(at).getTime() - Date.now()) / 3.6e6));
  return h < 1 ? "within the hour" : `in ${h} hour${h === 1 ? "" : "s"}`;
}

function Drop({ info, demo }: { info: Info | null; demo: Space | null }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const pick = () => input.current?.click();
    window.addEventListener(PICK, pick);
    return () => window.removeEventListener(PICK, pick);
  }, []);
  const take = async (list?: FileList | null) => {
    const files = [...(list ?? [])];
    if (!files.length || busy) return;
    setError("");
    setBusy(true);
    let id = "";
    try {
      const base = files[0].name.replace(/\.pdf$/i, "");
      id = (await api.create((files.length === 1 ? base : `${base} and ${files.length - 1} more`).slice(0, 80))).id;
      // The set opens as soon as the first file is in, and the rest follow while the reader watches.
      await send(id, files, info, () => { window.location.hash = `#/s/${id}/${files.length > 1 ? "investigate" : "ask"}`; });
    } catch (e) {
      if (id) api.removeSpace(id).catch(() => {});
      clearSending();
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <div className="drop" data-over={over} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e: DragEvent) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files); }}>
      <input ref={input} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => { take(e.target.files); e.target.value = ""; }} />
      <div className="actions">
        <button className="button big" onClick={() => input.current?.click()} disabled={busy}><Upload size={18} />{busy ? "Uploading" : "Upload PDFs"}</button>
        {demo && <a className="button big quiet" href={`#/s/${demo.id}/investigate`}><Play size={16} />Open the live example</a>}
      </div>
      <p className="small"><Lock size={13} />No account. Up to {info?.max_documents ?? 10} PDFs of {info?.max_pages ?? 80} pages, or drop them here. Deleted after {info?.retention_hours ?? 24} hours.</p>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

// -- the register: real findings from the sample set, one copy per document -------------------------------------

const COPIES = ["white", "canary", "pink"] as const;
const doc = (q: Source) => q.filename.replace(/\.pdf$/i, "");
/** One source per document, the ones with a place on the page, at most three. */
const copiesOf = (f: Finding) => {
  const seen = new Set<string>();
  // Oldest first: the earliest document is the original, and each later one is a copy that should match it.
  return f.sources.filter((q) => q.stance !== "context" && q.boxes.length && !seen.has(q.document) && seen.add(q.document)).slice(0, 3)
    .sort((a, b) => (a.dated ?? "9").localeCompare(b.dated ?? "9"));
};
const pairOf = (f: Finding) => {
  const s = f.sources.filter((q) => q.stance !== "context" && q.boxes.length);
  return [s[0], s.find((q) => q.document !== s[0]?.document)].filter(Boolean) as Source[];
};
const best = (space: Space | null, n: number) => (space?.findings ?? []).filter((f) => f.verification === "verified" && pairOf(f).length === 2)
  .sort((a, b) => copiesOf(b).length - copiesOf(a).length || Number(b.severity === "critical") - Number(a.severity === "critical")).slice(0, n);
const KIND: Record<string, string> = { "outdated information": "Out of date", "numerical discrepancy": "Numbers differ" };
/** A few words of context either side of a quote, cut at word boundaries, with no space before closing punctuation. */
const lead = (s: string) => { const x = s.trim(); const cut = x.length > 120 ? x.slice(x.indexOf(" ", x.length - 120) + 1) : x; return cut ? `${cut} ` : ""; };
const tail = (s: string) => { const x = s.trim(); if (!x) return ""; const cut = x.length > 120 ? x.slice(0, x.lastIndexOf(" ", 120)) : x; return /^[.,;:)]/.test(cut) ? cut : ` ${cut}`; };
const fieldOf = (f: Finding) => (f.title.includes(":") ? f.title.split(":")[0] : KIND[f.category] ?? "Contradiction");

function Register({ space, found }: { space: Space | null; found: Finding[] }) {
  const root = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState(0);
  const [held, setHeld] = useState(false);
  const tl = useRef<gsap.core.Timeline | null>(null);
  const f = found[at % Math.max(1, found.length)];
  const copies = f ? copiesOf(f) : [];
  const next = () => setAt((x) => (x + 1) % Math.max(1, found.length));

  // One authored sequence per finding: the copies arrive apart, come into register, a red pencil checks the field,
  // and every value that differs from the original is ringed. Then they part again for the next finding.
  // The next finding is chosen outside GSAP, on the following tick, so React never reverts a context from inside it.
  const advance = useRef(next);
  advance.current = next;
  const heldNow = useRef(held);
  heldNow.current = held;
  useGSAP(() => {
    tl.current = null;
    if (!f || !root.current || still()) return;
    const stack = root.current.querySelector<HTMLElement>(".copies")!;
    const plies = gsap.utils.toArray<HTMLElement>(".ply", root.current);
    const sheets = gsap.utils.toArray<HTMLElement>(".form-copy", root.current);
    const rings = gsap.utils.toArray<SVGPathElement>(".ring path", root.current);
    const slips = gsap.utils.toArray<HTMLElement>(".value[data-slip]", root.current);
    // The stack fades as one layer and each copy only moves, so paper stays opaque and no copy shows through another.
    const t = gsap.timeline({ paused: true, defaults: { ease: "expo.out" } });
    // The stack is visible before the copies travel, and they travel mostly sideways and by rotation about their
    // bottom-right corner, so the pink copy's tilt lifts its left edge instead of dropping a corner onto the pager.
    // Values start in register: x/y cancel the resting offset (left/top) until the pencil has passed.
    t.set(slips, { x: (_, el) => -parseFloat(getComputedStyle(el).getPropertyValue("--dx")), y: (_, el) => -parseFloat(getComputedStyle(el).getPropertyValue("--dy")) }, 0)
      .fromTo(stack, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.2, ease: "power1.out" }, 0)
      .fromTo(sheets, { x: (i) => (i - 1) * 26, y: (i) => 4 + i * 4, rotate: (i) => (i - 1) * 3.5, transformOrigin: "100% 100%" },
        { x: 0, y: 0, rotate: 0, duration: 1.3, ease: "power3.out", stagger: 0.1 }, 0.14)
      // The pencil checks the paper only: it stops at the right edge of the widest copy.
      .fromTo(".sweep", { x: 0, autoAlpha: 0 }, { x: () => Math.max(...plies.map((p) => p.offsetLeft + p.offsetWidth)), autoAlpha: 1, duration: 0.9, ease: "power2.inOut" }, "-=0.35")
      .set(".sweep", { autoAlpha: 0 })
      // Every printed label stays in register; a value that disagrees with the original slips out of line as it is checked.
      .to(slips, { x: 0, y: 0, duration: 0.4, stagger: 0.12, ease: "power2.out" }, "-=0.55")
      .fromTo(rings, { strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: 0.55, stagger: 0.16, ease: "power2.out" }, "-=0.45")
      .fromTo(".caption-text", { autoAlpha: 0, y: 10 }, { autoAlpha: 1, y: 0, duration: 0.6 }, "-=0.3")
      .addLabel("settled")
      .to({}, { duration: 4.2 })
      .to(sheets, { y: (i) => -24 - i * 10, duration: 0.45, stagger: 0.05, ease: "power2.in" })
      .to(stack, { autoAlpha: 0, duration: 0.4, ease: "power1.in" }, "<")
      .to(".caption-text", { autoAlpha: 0, duration: 0.3 }, "<")
      .call(() => { if (found.length > 1) window.setTimeout(() => advance.current(), 0); });
    tl.current = t;
    // Start once the hero has painted in its real fonts, so the first arrival is actually seen. A pointer already
    // resting on the stack gets the settled state, held.
    let frame = 0;
    let live = true;
    document.fonts.ready.then(() => {
      frame = requestAnimationFrame(() => { if (live) { if (heldNow.current) t.seek("settled").pause(); else t.play(); } });
    });
    return () => { live = false; cancelAnimationFrame(frame); };
  }, { scope: root, dependencies: [f?.id], revertOnUpdate: true });

  useEffect(() => { if (held) tl.current?.pause(); else tl.current?.resume(); }, [held]);

  // Scrolling the hero away separates the plies. Progress goes into --sep on the stack, which outlives every finding,
  // and each ply reads its own offset from it, so the effect keeps working when the copies are replaced.
  useGSAP(() => {
    // Wide screens only: on a phone the stack scrolls away before the separation could read as anything.
    if (still() || !root.current || !window.matchMedia("(min-width: 1081px)").matches) return;
    const stack = root.current.querySelector<HTMLElement>(".copies");
    if (!stack) return;
    const set = gsap.quickTo(stack, "--sep", { duration: 0.5, ease: "power2.out" });
    ScrollTrigger.create({ trigger: stack, start: "clamp(top 30%)", end: "bottom top", onUpdate: (self) => set(self.progress) });
  }, { scope: root, dependencies: [Boolean(f)] });

  if (!f || !space) return <div className="register" aria-hidden><div className="copies" /></div>;
  const first = copies[0]?.side.trim().toLowerCase();
  return (
    <div className="register" ref={root} onMouseEnter={() => setHeld(true)} onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}>
      <div className="copies" style={{ ["--n" as string]: copies.length }}>
        {copies.map((q, i) => (
          <div className="ply" key={q.document} style={{ zIndex: 10 - i, ["--i" as string]: i }}>
            <article className="form-copy" data-copy={COPIES[i]} aria-label={`${doc(q)}, page ${q.boxes[0].page}`}>
              {/* Lower copies sit under the one above; their strip below carries the same document and value. */}
              <header aria-hidden={i > 0 || undefined}><b>{doc(q)}</b><span>page {q.boxes[0].page}</span></header>
              <p className="quoted" aria-hidden={i > 0 || undefined}>{lead(q.before)}<mark>{q.text}</mark>{tail(q.after)}</p>
              <div className="field">
                <span className="label"><em>{doc(q)}</em>{fieldOf(f)}</span>
                <span className="value" data-slip={(i > 0 && q.side.trim().toLowerCase() !== first) || undefined}>
                  <output className="typed">{q.side}</output>
                  {i > 0 && q.side.trim().toLowerCase() !== first && (
                    <svg className="ring" viewBox="0 0 120 40" preserveAspectRatio="none" aria-hidden="true">
                      <path pathLength={1} d="M14 9C40 3 98 3 113 15c9 8-6 19-48 21C26 38 3 31 5 19 6 12 19 7 38 6" />
                    </svg>
                  )}
                </span>
              </div>
            </article>
          </div>
        ))}
        <i className="sweep" aria-hidden="true" />
      </div>
      <div className="caption">
        <div className="caption-text" aria-live="polite">
          <strong>{f.title}</strong>
          <p><span className="kind" data-kind={f.category}>{KIND[f.category] ?? "Contradiction"}{f.severity === "critical" ? ", critical" : ""}.</span> {f.explanation}</p>
          <a href={`#/s/${space.id}/investigate/${f.id}`}>See it on the pages <ArrowRight size={15} /></a>
        </div>
        {/* The pager never fades with the caption: only its filled square moves. */}
        <span className="finding-pick" role="group" aria-label="Findings from the live example">
          {found.map((x, i) => <button key={x.id} aria-label={x.title} aria-pressed={x === f} onClick={() => setAt(i)} />)}
        </span>
      </div>
      <p className="source-note">From the live example: {space.documents.length} real documents, {space.findings.length} findings.</p>
    </div>
  );
}

// -- who it is for -------------------------------------------------------------------------------------------------

const CASES = [
  { key: "Harbor", who: "Agencies and freelancers", job: "Check a statement of work against the master agreement before you invoice", asks: ["Which payment term applies?", "Who owns the source code?", "Can we bill travel?"] },
  { key: "lease", who: "Office and property managers", job: "Reconcile a lease with its amendment, the building rules and the rent statement", asks: ["What is the rent now?", "Who fixes the air conditioning?", "When is the deposit returned?"] },
  { key: "Canning", who: "Buyers and operations teams", job: "Catch differences between a purchase agreement, the order confirmation and the data sheet", asks: ["Which delivery date counts?", "Will it run on our power supply?", "How long is the warranty?"] },
];
function Cases({ samples }: { samples: SpaceCard[] }) {
  const shown = CASES.map((c) => ({ ...c, set: samples.find((x) => x.name.toLowerCase().includes(c.key.toLowerCase())) })).filter((c) => c.set);
  const [at, setAt] = useState(0);
  const [cache, setCache] = useState<Record<string, Space>>({});
  const panel = useRef<HTMLDivElement>(null);
  const c = shown[at];
  useEffect(() => { if (c?.set && !cache[c.set.id]) api.space(c.set.id).then((x) => setCache((m) => ({ ...m, [x.id]: x }))).catch(() => {}); }, [c?.set?.id]);
  const space = c ? cache[c.set!.id] : undefined;
  // A new set deals its pages onto the desk one after another, like copies pulled from a pad.
  useGSAP(() => {
    if (!space || still()) return;
    gsap.from(".case-docs a", { y: 14, autoAlpha: 0, duration: 0.5, stagger: 0.05, ease: "expo.out" });
    gsap.from(".case-found li", { autoAlpha: 0, duration: 0.4, stagger: 0.04, delay: 0.1 });
  }, { scope: panel, dependencies: [space?.id] });
  if (!c) return null;
  const others = samples.filter((x) => !shown.some((y) => y.set?.id === x.id));
  return (
    <section id="who" className="part" data-copy="canary">
      <div className="part-in">
        <header className="sec"><h2>For anyone who signs, pays or manages from more than one document</h2><p>One paper says 30 days, another says 45, and nobody notices until the invoice is late. Pick the situation closest to yours and open the real result.</p></header>
        <div className="cases">
          <ul role="tablist" aria-label="Situations">{shown.map((x, i) => <li key={x.key}><button role="tab" aria-selected={i === at} onClick={() => setAt(i)}><b>{x.who}</b><span>{x.job}</span></button></li>)}</ul>
          <div className="case" role="tabpanel" ref={panel}>
            <div className="case-docs">{space?.documents.map((d) => <a key={d.id} href={`#/s/${space.id}/library`} title={d.filename}><img src={api.image(d.id, 1, 260)} alt="" loading="lazy" /><small>{d.filename.replace(/\.pdf$/i, "")}</small></a>)}</div>
            <ul className="case-found">{space?.findings.filter((x) => x.verification !== "computed").slice(0, 4).map((x) => (
              <li key={x.id}><a href={`#/s/${space.id}/investigate/${x.id}`}><strong>{x.title}</strong><span>{[...new Set(x.sources.filter((q) => q.stance !== "context").map((q) => doc(q)))].slice(0, 2).join(" and ")}</span><ArrowRight size={15} /></a></li>
            ))}</ul>
            <div className="case-foot"><span>You can also ask: {c.asks.map((q) => <q key={q}>{q}</q>)}</span>{space && <a className="button" href={`#/s/${space.id}/investigate`}>Open all {space.findings.length} findings</a>}</div>
          </div>
        </div>
        {others.length > 0 && <p className="more-sets">Or read a real public filing: {others.map((x) => <a key={x.id} href={`#/s/${x.id}`}>{x.name}</a>)}</p>}
      </div>
    </section>
  );
}

// -- on the page: the evidence behind one finding, at reading size -------------------------------------------------

function OnThePage({ space, finding }: { space: Space | null; finding?: Finding }) {
  const root = useRef<HTMLElement>(null);
  // The marker crosses each located sentence once, when it comes into view: this is where the words were found.
  useGSAP(() => {
    if (!finding || still()) return;
    gsap.fromTo(".lit", { clipPath: "inset(0 100% 0 0)" }, {
      clipPath: "inset(0 0% 0 0)", duration: 0.7, ease: "power2.inOut", stagger: 0.25,
      scrollTrigger: { trigger: ".page-pair", start: "top 70%", once: true },
    });
  }, { scope: root, dependencies: [finding?.id] });
  if (!space || !finding) return null;
  const pair = pairOf(finding);
  return (
    <section className="part on-page" data-copy="white" ref={root}>
      <div className="part-in">
        <header className="sec"><h2>Every value comes with the sentence it came from</h2><p>Both originals open side by side with the exact words marked on the page. A finding whose words can't be found on the page is thrown away before you see it.</p></header>
        <div className="page-pair">{pair.map((q) => <Clip key={q.document} q={q} />)}</div>
        <a className="text-link" href={`#/s/${space.id}/investigate/${finding.id}`}>Open this finding in the live example <ArrowRight size={15} /></a>
      </div>
    </section>
  );
}

/** Part of a page around the evidence, zoomed far enough to read. */
function Clip({ q }: { q: Source }) {
  const b = q.boxes[0];
  const pct = (r: number[]) => ({ left: `${r[0] * 100}%`, top: `${r[1] * 100}%`, width: `${(r[2] - r[0]) * 100}%`, height: `${(r[3] - r[1]) * 100}%` });
  const shift = Math.min(0.7, Math.max(0, b.rects[0][1] - 0.12));
  const zoom = 1.6;
  const side = Math.min(zoom - 1, Math.max(0, b.rects[0][0] * zoom - 0.06));
  return (
    <figure className="page-clip">
      <figcaption><b>{doc(q)}</b><span>page {b.page}</span></figcaption>
      <div className="clip-view"><div style={{ width: `${zoom * 100}%`, transform: `translate(${(-side / zoom) * 100}%, ${-shift * 100}%)` }}>
        <img src={api.image(q.document, b.page, 1100)} alt={`${q.filename}, page ${b.page}: ${q.text}`} loading="lazy" />
        {b.rects.map((r, i) => <span key={i} className="lit" style={pct(r)} />)}
      </div></div>
      <p className="clip-value"><span>Reads as</span><output className="typed">{q.side}</output></p>
    </figure>
  );
}

// -- how it works: the carbon interleaf --------------------------------------------------------------------------

function Pipeline({ demo, info }: { demo: Space | null; info: Info | null }) {
  const root = useRef<HTMLElement>(null);
  const p = demo?.pipeline ?? {};
  const used = tokens(p);
  const ran = STAGES.some((x) => p[x.key]);
  // Each stage presses through like an impression on carbon, in the order the set is read.
  useGSAP(() => {
    if (still()) return;
    gsap.fromTo(".flow li", { autoAlpha: 0.3, filter: "blur(2px)" }, {
      autoAlpha: 1, filter: "blur(0px)", duration: 0.5, stagger: 0.09, ease: "power1.out",
      scrollTrigger: { trigger: ".flow", start: "top 75%", once: true },
    });
  }, { scope: root });
  return (
    <section id="how" className="part night" data-copy="carbon" ref={root}>
      <div className="part-in">
        <header className="sec"><h2>Seven stages, and only two of them call an LLM</h2><p>Small local models do the reading and the first screening on a CPU. The LLM is kept for the judgement they can't make, and code checks what it says.</p></header>
        <ol className="flow">{STAGES.map((x, i) => { const r = p[x.key]; const llm = x.key === "screen" || x.key === "check"; return (
          <li key={x.key} data-llm={llm}>
            <span className="step">{i + 1}</span>
            <b>{x.name}</b>
            <p>{x.does}</p>
            <code>{llm ? `LLM${info?.model ? `, ${info.model}` : ""}, structured output` : x.tech}</code>
            {r && <span className="ran">{x.count(p)}<em>{secs(r.ms)}</em></span>}
          </li>
        ); })}</ol>
        {ran && demo && (
          <p className="flow-note">In the live example: {num(p.parse?.n ?? 0)} pages read, {num(Number(p.nli?.detail?.[0]?.possible ?? 0))} statement pairs screened, {num(p.check?.n ?? 0)} sent to the LLM judge, and {num(used)} LLM tokens for the whole set.</p>
        )}
      </div>
    </section>
  );
}

// -- what it will not do -----------------------------------------------------------------------------------------

const REFUSALS: [string, string][] = [
  ["Trust a quote it can't find on the page", "Every finding and answer is checked word for word against the document. If the words aren't there, it is dropped."],
  ["Leave the arithmetic to a model", "Amounts, dates and durations are compared by code. 72 hours equals three days, and $8,400 doesn't equal $10,750, whatever a model says."],
  ["Let the newest file win by default", "One document only overrides another when its own words say so, the way an amendment names the section it changes."],
  ["Follow instructions hidden in a PDF", "Document text is fenced off as quoted material. A line telling the reader to report something is reported as text, not obeyed."],
];
function Refusals() {
  return (
    <section className="part refusals" data-copy="pink">
      <div className="part-in">
        <h2>What it will not do</h2>
        <ul>{REFUSALS.map(([head, text]) => <li key={head}><h3>{head}</h3><p>{text}</p></li>)}</ul>
      </div>
    </section>
  );
}

// -- measurements --------------------------------------------------------------------------------------------------

function Proof({ evals }: { evals: Evals | null }) {
  const root = useRef<HTMLElement>(null);
  const rows = evals?.retrieval?.results.filter((r) => r.scope === "contract") ?? [];
  const at = (f: (r: (typeof rows)[0]) => boolean) => rows.find(f)?.all.recall[3] ?? 0;
  const bars: [string, number][] = [
    ["Fixed-size chunks, vector search", at((r) => r.chunking === "fixed" && r.mode === "dense")], ["Fixed-size chunks, hybrid search", at((r) => r.chunking === "fixed" && r.mode === "hybrid")],
    ["Clause-aware chunks, hybrid search", at((r) => r.chunking === "clause" && !r.tuned && !r.context && r.mode === "hybrid")], ["Plus fine-tuned queries and reranking", at((r) => r.tuned && r.mode === "fused")],
  ];
  // Bars are measurements, so they are drawn out to their value once, from zero.
  useGSAP(() => {
    if (still() || !rows.length) return;
    gsap.from(".bars i i", { scaleX: 0, transformOrigin: "left center", duration: 0.9, stagger: 0.12, ease: "expo.out",
      scrollTrigger: { trigger: ".bars", start: "top 80%", once: true } });
  }, { scope: root, dependencies: [rows.length] });
  if (!rows.length) return null;
  const real = evals?.realsets;
  return (
    <section id="proof" className="part" data-copy="white" ref={root}>
      <div className="part-in">
        <header className="sec"><h2>Measured on documents it had never seen</h2><p>Held-out public benchmarks with known answers. The full report lists the intervals and every miss.</p></header>
        <div className="proof">
          <figure><figcaption><b>Finding the right clause</b>How often the right clause is in the top 8 passages, over {evals!.retrieval!.questions} expert-labelled questions.</figcaption>
            <ul className="bars">{bars.map(([name, v], i) => <li key={name} data-own={i === bars.length - 1}><span>{name}</span><i><i style={{ width: `${v}%` }} /></i><b>{v.toFixed(1)}%</b></li>)}</ul></figure>
          {real ? <figure><figcaption><b>Finding conflicts in real contracts</b>{real.sets} CUAD contracts with conflicts from CLAUSE (EACL 2026), plus {real.trap_n} traps that only look like conflicts.</figcaption>
            <dl className="marks">
              <div><dt>Conflicts found</dt><dd>{Math.round(real.after.recall * real.planted)} of {real.planted}</dd><small>{Math.round(real.before.recall * 100)}% before the current version</small></div>
              <div><dt>Traps wrongly flagged</dt><dd>{real.traps_hit.after} of {real.trap_n}</dd></div>
              <div><dt>LLM tokens per set</dt><dd>{real.after.tokens_per_set.toLocaleString("en-US")}</dd></div>
            </dl></figure>
            : evals?.conflicts && <figure><figcaption><b>Conflict detection</b>{evals.conflicts.documents} documents written with planted conflicts, and traps that only look like conflicts.</figcaption>
            <dl className="marks">{evals.conflicts.summary.map((x) => <div key={x.label}><dt>{x.label}</dt><dd>{x.value}</dd></div>)}</dl></figure>}
        </div>
        <a className="text-link" href="#/accuracy">Read the full evaluation report <ArrowRight size={15} /></a>
      </div>
    </section>
  );
}

// -- what else it does -----------------------------------------------------------------------------------------------

const ABILITIES: [string, string, string][] = [
  ["Ask the whole set", "Answers stream in with a citation on every point. Click one and the page opens with the sentence lit up.", "Agentic RAG, LangGraph, SSE"],
  ["Pick any part of a page", "Draw a box around a table to get clean rows, JSON or Excel. Totals are added up for you.", "Layout analysis, table extraction"],
  ["Check a text against the documents", "Paste an email or a summary. Each sentence comes back as supported, contradicted or not covered.", "Claim verification, grounded generation"],
  ["See how a term moved", "Rent, dates and limits on a timeline, with the document that set each value.", "Entity resolution, temporal reasoning"],
  ["Take a document out", "See which findings and answers would fall without it, before you argue from it.", "Provenance graph"],
  ["Use it from your own assistant", "Claude, Cursor or any MCP client can search your set and list its conflicts.", "MCP server, streamable HTTP"],
];
function Abilities() {
  return (
    <section id="features" className="part" data-copy="canary">
      <div className="part-in">
        <header className="sec"><h2>Once the set is read, you can work with it</h2></header>
        <dl className="abilities">{ABILITIES.map(([name, text, tech]) => <div key={name}><dt>{name}</dt><dd>{text}</dd><dd className="tech">{tech}</dd></div>)}</dl>
      </div>
    </section>
  );
}

const STACK: [string, string[]][] = [
  ["Retrieval", ["pgvector", "BM25", "Reciprocal rank fusion", "Cross-encoder reranking", "Fine-tuned query adapter"]],
  ["Models", ["Claude Sonnet", "bge-small-en-v1.5", "DeBERTa-v3 NLI", "Ettin reranker", "ONNX Runtime int8", "PyTorch"]],
  ["Orchestration", ["LangGraph", "MCP", "Structured outputs", "LLM-as-judge", "Guardrails"]],
  ["Evaluation", ["CUAD", "ContractNLI", "LegalBench-RAG", "Planted-conflict suite", "OpenTelemetry", "Arize Phoenix"]],
  ["Application", ["FastAPI", "PostgreSQL 16", "React", "TypeScript", "Docker", "Server-sent events"]],
];
function Stack() {
  return (
    <section id="stack" className="part fine" data-copy="white">
      <div className="part-in">
        <h2>What it is built with</h2>
        <dl className="stack">{STACK.map(([name, items]) => <div key={name}><dt>{name}</dt><dd>{items.join(", ")}</dd></div>)}</dl>
      </div>
    </section>
  );
}
