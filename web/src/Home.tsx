import { ArrowRight, FolderOpen, Trash2, Upload } from "lucide-react";
import { type DragEvent, useEffect, useRef, useState } from "react";
import { api, type Evals, type Finding, type Info, type Source, type Space, type SpaceCard } from "./api";
import { Footer, Header } from "./Shell";
import { readPrefs } from "./store";

export function Home() {
  const [info, setInfo] = useState<Info | null>(null);
  const [spaces, setSpaces] = useState<{ mine: SpaceCard[]; samples: SpaceCard[] }>({ mine: [], samples: [] });
  const [error, setError] = useState("");
  useEffect(() => {
    document.documentElement.dataset.theme = readPrefs().dark ? "dark" : "light";
    api.info().then(setInfo).catch(() => {});
    api.spaces().then(setSpaces).catch((e: Error) => setError(e.message));
  }, []);
  const remove = async (w: SpaceCard) => {
    if (!window.confirm(`Delete "${w.name}" and everything in it now?`)) return;
    await api.removeSpace(w.id).catch((e: Error) => setError(e.message));
    setSpaces((s) => ({ ...s, mine: s.mine.filter((x) => x.id !== w.id) }));
  };
  return (
    <>
      <Header />
      <main className="home">
        <section className="hero">
          <div>
            <h1>Find where your documents <mark>disagree</mark></h1>
            <p className="lead">
              Upload an agreement with its amendments, orders and invoices. See every conflict side by side on the
              original pages, and ask questions that are answered with the exact sentence.
            </p>
            <Drop info={info} />
            {error && <p className="error" role="alert">{error}</p>}
          </div>
          <Preview sample={spaces.samples[0]} />
        </section>

        {spaces.mine.length > 0 && (
          <section>
            <h2>Your documents</h2>
            <ul className="files">
              {spaces.mine.map((w) => (
                <li key={w.id}>
                  <a href={`#/s/${w.id}`}><FolderOpen size={18} /><span><strong>{w.name}</strong><small>{w.documents} {w.documents === 1 ? "document" : "documents"}, {w.open} open {w.open === 1 ? "finding" : "findings"}, deleted {until(w.expires_at)}</small></span></a>
                  <button className="icon" onClick={() => remove(w)} aria-label={`Delete ${w.name}`}><Trash2 size={17} /></button>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <h2>Try it on these</h2>
          <ul className="samples">
            {spaces.samples.map((w) => (
              <li key={w.id}><a href={`#/s/${w.id}`}>
                <span className="thumb">{w.cover && <img src={api.image(w.cover, 1, 260)} alt="" loading="lazy" />}</span>
                <span><strong>{w.name}</strong><small>{w.note || `${w.pages} pages`}</small>{w.open > 0 && <small>{w.documents} documents, {w.open} findings</small>}</span>
              </a></li>
            ))}
          </ul>
        </section>
        <How />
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

function Drop({ info }: { info: Info | null }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const send = async (list?: FileList | null) => {
    const files = [...(list ?? [])];
    if (!files.length || busy) return;
    setError("");
    try {
      const name = files.length === 1 ? files[0].name.replace(/\.pdf$/i, "") : `${files.length} documents, ${files[0].name.replace(/\.pdf$/i, "")}`;
      const { id } = await api.create(name.slice(0, 80));
      let sent = 0;
      for (const f of files) {
        setBusy(`Uploading ${sent + 1} of ${files.length}`);
        try {
          await api.upload(id, f, info);
          sent++;
        } catch (e) {
          // Keep what worked. A set with nothing in it is removed again.
          if (!sent) { await api.removeSpace(id).catch(() => {}); throw e; }
          break;
        }
      }
      window.location.hash = `#/s/${id}/${files.length > 1 ? "investigate" : "ask"}`;
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  };
  return (
    <div className={`drop ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e: DragEvent) => { e.preventDefault(); setOver(false); send(e.dataTransfer.files); }}>
      <input ref={input} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => { send(e.target.files); e.target.value = ""; }} />
      <button className="button big" onClick={() => input.current?.click()} disabled={Boolean(busy)}><Upload size={18} />{busy || "Choose PDFs"}</button>
      <p className="small">or drop them here. Up to {info?.max_documents ?? 12} files of {info?.max_pages ?? 80} pages. Everything is deleted after {info?.retention_hours ?? 24} hours.</p>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

/** A real finding from the sample set, with both originals. */
function Preview({ sample }: { sample?: SpaceCard }) {
  const [space, setSpace] = useState<Space | null>(null);
  const [at, setAt] = useState(0);
  useEffect(() => { if (sample) api.space(sample.id).then(setSpace).catch(() => {}); }, [sample]);
  const pair = (f: Finding) => {
    const s = f.sources.filter((q) => q.stance !== "context" && q.boxes.length);
    return [s[0], s.find((q) => q.document !== s[0]?.document)].filter(Boolean) as Source[];
  };
  const found = (space?.findings ?? []).filter((f) => f.verification === "verified" && pair(f).length === 2).slice(0, 4);
  const f = found[at % Math.max(1, found.length)];
  if (!f) return <div className="preview" aria-hidden />;
  return (
    <div className="preview">
      <div className="pair-view">{pair(f).map((q) => <Scrap key={`${f.id}-${q.position}`} q={q} />)}</div>
      <div className="preview-card">
        <strong>{f.title}</strong>
        <p>{f.explanation}</p>
        <div className="preview-foot">
          <span className="dots">{found.map((x, i) => <button key={x.id} aria-label={x.title} aria-pressed={x === f} onClick={() => setAt(i)} />)}</span>
          <a href={`#/s/${space!.id}/investigate/${f.id}`}>See it on the pages <ArrowRight size={15} /></a>
        </div>
      </div>
    </div>
  );
}

function Scrap({ q }: { q: Source }) {
  const b = q.boxes[0];
  const top = Math.max(0, b.rects[0][1] - 0.075);
  return (
    <figure className="scrap">
      <div style={{ transform: `translateY(${-top * 100}%)` }}>
        <img src={api.image(q.document, b.page, 1100)} alt={`${q.filename}, page ${b.page}: ${q.text}`} />
        {b.rects.map((r, i) => <span key={i} className="lit" data-mark={q.stance} data-active style={{ left: `${r[0] * 100}%`, top: `${r[1] * 100}%`, width: `${(r[2] - r[0]) * 100}%`, height: `${(r[3] - r[1]) * 100}%`, animationDelay: `${250 + i * 90}ms` }} />)}
      </div>
      <figcaption><b data-mark={q.stance}>{q.side}</b>{q.kind || q.title}</figcaption>
    </figure>
  );
}

function How() {
  const [evals, setEvals] = useState<Evals | null>(null);
  useEffect(() => { api.evals().then(setEvals).catch(() => {}); }, []);
  const rows = evals?.retrieval?.results.filter((r) => r.scope === "contract") ?? [];
  const ours = rows.find((r) => r.tuned && r.mode === "fused");
  const basic = rows.find((r) => r.chunking === "fixed" && r.mode === "dense");
  return (
    <section className="proof">
      <div>
        <h2>How a conflict is found</h2>
        <ol>
          <li><strong>Each document becomes single statements.</strong> One value or one rule each, tied to its place on the page.</li>
          <li><strong>Statements on the same matter are paired.</strong> Amounts, dates and periods are compared by code, not by a model.</li>
          <li><strong>A second reader tries to prove each conflict wrong.</strong> It goes back to the text around both sides and looks for exceptions, scope and dates.</li>
          <li><strong>You decide.</strong> The app shows which document says it prevails, and never assumes the newest one wins.</li>
        </ol>
      </div>
      {evals?.conflicts ? (
        <a className="score" href="#/accuracy">
          {evals.conflicts.summary.slice(0, 3).map((x) => <span key={x.label} className="fact"><b>{x.value}</b>{x.label}</span>)}
          <span className="more">Tested on {evals.conflicts.documents} documents with planted conflicts and traps. See every result <ArrowRight size={15} /></span>
        </a>
      ) : ours && basic && (
        <a className="score" href="#/accuracy"><span className="small">Answer text found in the top 8 passages</span><Bar label="ClauseLight" value={ours.all.recall[3]} strong /><Bar label="Basic vector search" value={basic.all.recall[3]} /><span className="more">See every test <ArrowRight size={15} /></span></a>
      )}
    </section>
  );
}

export function Bar({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return <span className={`bar-row ${strong ? "strong" : ""}`}><span>{label}</span><span className="track"><span style={{ width: `${value}%` }} /></span><b>{Math.round(value)}%</b></span>;
}
