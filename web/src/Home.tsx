import { ArrowRight, FileText, Trash2, Upload } from "lucide-react";
import { type DragEvent, useEffect, useRef, useState } from "react";
import {
  type Card,
  type Contract,
  type Evals,
  getContract,
  getDocuments,
  getEvals,
  getInfo,
  type Info,
  pageUrl,
  removeContract,
  upload,
} from "./api";
import { Footer, Header } from "./Shell";

export function Home() {
  const [info, setInfo] = useState<Info | null>(null);
  const [docs, setDocs] = useState<{ mine: Card[]; samples: Card[] }>({ mine: [], samples: [] });
  const [error, setError] = useState("");

  useEffect(() => {
    getInfo().then(setInfo).catch(() => {});
    getDocuments()
      .then(setDocs)
      .catch((e: Error) => setError(e.message));
  }, []);

  const remove = async (id: string) => {
    if (!window.confirm("Delete this contract and its answers now?")) return;
    await removeContract(id).catch((e: Error) => setError(e.message));
    setDocs((d) => ({ ...d, mine: d.mine.filter((x) => x.id !== id) }));
  };

  return (
    <>
      <Header />
      <main className="home">
        <section className="hero">
          <div>
            <h1>
              Read the contract <mark>before you sign it</mark>
            </h1>
            <p className="lead">
              Upload an agreement and ask about it in plain words. Every answer points to the exact
              sentence on the page, and you are told when the contract doesn't say.
            </p>
            <Drop info={info} />
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
          </div>
          <Preview sample={docs.samples[0]} />
        </section>

        {docs.mine.length > 0 && (
          <section>
            <h2>Your contracts</h2>
            <ul className="files">
              {docs.mine.map((d) => (
                <li key={d.id}>
                  <a href={`#/c/${d.id}`}>
                    <FileText size={18} aria-hidden />
                    <span>
                      <strong>{d.title || d.filename}</strong>
                      <small>
                        {d.status === "ready"
                          ? `${d.page_count} pages, deleted ${until(d.expires_at)}`
                          : d.status === "failed"
                            ? d.error
                            : d.stage}
                      </small>
                    </span>
                  </a>
                  <button className="icon" onClick={() => remove(d.id)} aria-label={`Delete ${d.title}`}>
                    <Trash2 size={17} />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <h2>No contract handy? Open a real one</h2>
          <ul className="samples">
            {docs.samples.map((d) => (
              <li key={d.id}>
                <a href={`#/c/${d.id}`}>
                  <span className="thumb">
                    <img src={pageUrl(d.id, 1, 260)} alt="" loading="lazy" />
                  </span>
                  <span>
                    <strong>{d.title}</strong>
                    <small>
                      {d.page_count} pages. {d.overview}
                    </small>
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </section>

        <Proof />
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
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const send = async (file?: File) => {
    if (!file || busy) return;
    setError("");
    setBusy(true);
    try {
      window.location.hash = `#/c/${await upload(file, info)}`;
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    send(e.dataTransfer.files[0]);
  };
  return (
    <div
      className={`drop ${over ? "over" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        hidden
        onChange={(e) => {
          send(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      <button className="button big" onClick={() => input.current?.click()} disabled={busy}>
        <Upload size={18} aria-hidden /> {busy ? "Uploading" : "Choose a PDF"}
      </button>
      <p className="small">
        or drop it here. Up to {info?.max_pages ?? 80} pages and {info?.max_mb ?? 10} MB. Files are
        deleted after {info?.retention_hours ?? 24} hours.
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

const SHOWN = ["exit", "cap", "ip", "payment"];

/** A real sample contract, cycling through terms the app found in it. */
function Preview({ sample }: { sample?: Card }) {
  const [doc, setDoc] = useState<Contract | null>(null);
  const [at, setAt] = useState(0);
  useEffect(() => {
    if (sample) getContract(sample.id).then(setDoc).catch(() => {});
  }, [sample]);
  const terms = (doc?.terms ?? []).filter(
    (t) => SHOWN.includes(t.key) && t.quotes?.[0]?.boxes.length,
  );
  if (!doc || !terms.length) return <div className="preview" aria-hidden />;
  const term = terms[at % terms.length];
  const quote = term.quotes![0];
  const box = quote.boxes[0];
  const page = doc.pages[box.page - 1];
  const middle = (box.rects[0][1] + box.rects[box.rects.length - 1][3]) / 2;
  return (
    <div className="preview">
      <div className="sheet">
        <div
          className="sheet-page"
          style={{
            aspectRatio: `${page.width} / ${page.height}`,
            transform: `translateY(${-Math.min(0.66, Math.max(0, middle - 0.17)) * 100}%)`,
          }}
        >
          <img src={pageUrl(doc.id, box.page)} alt={`Page ${box.page} of the sample contract`} />
          {box.rects.map(([x0, y0, x1, y1], j) => (
            <span
              key={`${term.key}-${j}`}
              className="hit"
              data-active="true"
              style={{
                left: `${x0 * 100}%`,
                top: `${y0 * 100}%`,
                width: `${(x1 - x0) * 100}%`,
                height: `${(y1 - y0) * 100}%`,
                animationDelay: `${350 + j * 110}ms`,
              }}
            />
          ))}
        </div>
      </div>
      <div className="preview-card">
        <div className="pills" role="group" aria-label="Key terms in the sample contract">
          {terms.map((t, i) => (
            <button key={t.key} aria-pressed={t === term} onClick={() => setAt(i)}>
              {t.name}
            </button>
          ))}
        </div>
        <p aria-live="polite">{term.summary}</p>
        <a href={`#/c/${doc.id}`}>
          Open this contract <ArrowRight size={15} aria-hidden />
        </a>
      </div>
    </div>
  );
}

function Proof() {
  const [evals, setEvals] = useState<Evals | null>(null);
  useEffect(() => {
    getEvals().then(setEvals).catch(() => {});
  }, []);
  const rows = evals?.retrieval?.results.filter((r) => r.scope === "contract") ?? [];
  const ours = rows.find((r) => r.tuned && r.mode === "fused");
  const plain = rows.find((r) => r.chunking === "fixed" && r.mode === "dense");
  return (
    <section className="proof">
      <div>
        <h2>How an answer is made</h2>
        <ol>
          <li>
            <strong>Split by clause.</strong> The contract's own numbering decides where passages
            begin and end.
          </li>
          <li>
            <strong>Search two ways.</strong> Keywords catch exact terms, embeddings catch meaning,
            and a reranker weighs both.
          </li>
          <li>
            <strong>Read, then search again if needed.</strong> "Not in this contract" is only said
            after a second look.
          </li>
          <li>
            <strong>Check every quote.</strong> If a quote or a number isn't in the contract, the
            point is redone or removed.
          </li>
        </ol>
      </div>
      {ours && plain && (
        <a className="score" href="#/accuracy">
          <span className="small">Answer text found in the top 8 passages</span>
          <Bar label="ClauseLight" value={ours.all.recall[3]} strong />
          <Bar label="Basic vector search" value={plain.all.recall[3]} />
          <span className="more">
            {evals!.retrieval!.questions} lawyer-labelled questions. See every test{" "}
            <ArrowRight size={15} aria-hidden />
          </span>
        </a>
      )}
    </section>
  );
}

export function Bar({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return (
    <span className={`bar ${strong ? "strong" : ""}`}>
      <span>{label}</span>
      <span className="track">
        <span style={{ width: `${value}%` }} />
      </span>
      <b>{Math.round(value)}%</b>
    </span>
  );
}
