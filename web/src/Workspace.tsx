import { ArrowLeft, ChevronDown, CornerDownLeft, RotateCcw } from "lucide-react";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  type Answer,
  ask,
  type Contract,
  getContract,
  type Passage,
  type Quote,
  type Term,
} from "./api";
import { Header, Logo } from "./Shell";
import { type Focus, Viewer } from "./Viewer";

type Show = (quotes: Quote[], active: number) => void;

export function Workspace({ id }: { id: string }) {
  const [doc, setDoc] = useState<Contract | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"terms" | "ask">("terms");
  const [pane, setPane] = useState<"panel" | "pages">("panel");
  const [focus, setFocus] = useState<Focus | null>(null);

  useEffect(() => {
    let timer = 0;
    let gone = false;
    const load = () =>
      getContract(id)
        .then((d) => {
          if (gone) return;
          setDoc(d);
          const busy =
            d.status === "queued" ||
            d.status === "working" ||
            (d.status === "ready" && d.terms_status === "working");
          if (busy) timer = window.setTimeout(load, 900);
        })
        .catch((e: Error) => !gone && setError(e.message));
    load();
    return () => {
      gone = true;
      window.clearTimeout(timer);
    };
  }, [id]);

  const show = useCallback<Show>((quotes, active) => {
    setPane("pages");
    setFocus((f) => ({ quotes, active, nonce: (f?.nonce ?? 0) + 1 }));
  }, []);

  if (error || doc?.status === "failed")
    return (
      <>
        <Header />
        <main className="notice">
          <h1>This contract can't be opened</h1>
          <p>{error || doc?.error}</p>
          <a className="button" href="#/">
            Choose another file
          </a>
        </main>
      </>
    );
  if (!doc) return <div className="notice" aria-busy="true" />;
  if (doc.status !== "ready")
    return (
      <>
        <Header />
        <main className="notice">
          <h1>Reading {doc.filename}</h1>
          <div
            className="progress"
            role="progressbar"
            aria-valuenow={Math.round(doc.progress * 100)}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <span style={{ width: `${Math.max(3, doc.progress * 100)}%` }} />
          </div>
          <p aria-live="polite">{doc.stage}</p>
        </main>
      </>
    );

  return (
    <div className="work" data-pane={pane}>
      <header className="work-top">
        <a className="icon" href="#/" aria-label="Back to all contracts">
          <ArrowLeft size={18} />
        </a>
        <Logo />
        <h1 title={doc.title}>{doc.title}</h1>
        <div className="switch" role="group" aria-label="View">
          <button aria-pressed={pane === "panel"} onClick={() => setPane("panel")}>
            Answers
          </button>
          <button aria-pressed={pane === "pages"} onClick={() => setPane("pages")}>
            Contract
          </button>
        </div>
      </header>
      <Viewer doc={doc} focus={focus} />
      <aside className="panel">
        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={tab === "terms"} onClick={() => setTab("terms")}>
            Key terms
          </button>
          <button role="tab" aria-selected={tab === "ask"} onClick={() => setTab("ask")}>
            Ask
          </button>
        </div>
        <div className="scroll" hidden={tab !== "terms"}>
          <Terms doc={doc} show={show} />
        </div>
        <Ask doc={doc} show={show} hidden={tab !== "ask"} />
      </aside>
    </div>
  );
}

// -- key terms --------------------------------------------------------------------------------

function Terms({ doc, show }: { doc: Contract; show: Show }) {
  if (doc.terms_status === "working")
    return (
      <div className="waiting" aria-live="polite">
        <p>Filling in the key terms. This takes about 20 seconds, and you can ask questions now.</p>
        {[...Array(5)].map((_, i) => (
          <span key={i} className="ghost" />
        ))}
      </div>
    );
  if (doc.terms_status === "failed")
    return (
      <p className="waiting">
        The key terms could not be filled in this time. Questions still work in the Ask tab.
      </p>
    );
  const found = doc.terms.filter((t) => t.found);
  const missing = doc.terms.filter((t) => !t.found);
  return (
    <>
      <p className="overview">{doc.overview}</p>
      <ul className="terms">
        {found.map((t) => (
          <TermRow key={t.key} term={t} show={show} />
        ))}
      </ul>
      {missing.length > 0 && (
        <>
          <h2>Not found in this contract</h2>
          <ul className="missing">
            {missing.map((t) => (
              <li key={t.key}>
                <span>{t.name}</span>
                <small>
                  {t.unverified
                    ? "Something is here, but it couldn't be verified. Ask about it."
                    : t.compare?.share
                      ? `${t.compare.share}% of public contracts have this`
                      : ""}
                </small>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function TermRow({ term, show }: { term: Term; show: Show }) {
  const [open, setOpen] = useState(false);
  const c = term.compare;
  return (
    <li>
      <h3>
        {term.name}
        {term.one_sided && <em>One-sided</em>}
        {c?.unusual && <em>Unusual wording</em>}
      </h3>
      <p>
        {term.summary} <Cites quotes={term.quotes ?? []} show={show} />
      </p>
      {c?.similar && c.similar.length > 0 && (
        <>
          <button className="toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
            Compare with other contracts <ChevronDown size={14} aria-hidden />
          </button>
          {open && (
            <div className="compare">
              <p>
                {c.share}% of 510 public contracts have this kind of clause.
                {c.unusual &&
                  " This one is worded less like its closest matches than 90% of them are."}{" "}
                Closest matches:
              </p>
              {c.similar.map((s) => (
                <blockquote key={s.contract + s.text.slice(0, 20)}>
                  {s.text}
                  <cite>{s.contract.split(" EX-")[0].slice(0, 70)}</cite>
                </blockquote>
              ))}
            </div>
          )}
        </>
      )}
    </li>
  );
}

/** One chip per page. Opening it highlights every quote behind the statement. */
function Cites({ quotes, show }: { quotes: Quote[]; show: Show }) {
  const pages = [...new Set(quotes.map((q) => q.page))];
  return (
    <>
      {pages.map((page) => (
        <button
          key={page}
          className="cite"
          onClick={() => show(quotes, quotes.findIndex((q) => q.page === page))}
          aria-label={`Show evidence on page ${page}`}
        >
          p.{page}
        </button>
      ))}
    </>
  );
}

// -- questions --------------------------------------------------------------------------------

const IDEAS = [
  "How can I get out of this early, and what does it cost me?",
  "What happens if a payment is late?",
  "What am I responsible for if something goes wrong?",
  "Who owns what gets made under this agreement?",
];

interface Pending {
  question: string;
  step: string;
  passages: Passage[];
  error?: string;
}

function Ask({ doc, show, hidden }: { doc: Contract; show: Show; hidden: boolean }) {
  const [answers, setAnswers] = useState<Answer[]>(doc.answers);
  const [pending, setPending] = useState<Pending | null>(null);
  const [text, setText] = useState("");
  const list = useRef<HTMLDivElement>(null);
  const busy = pending !== null && !pending.error;

  useEffect(() => {
    // Keep the newest question at the top, so its answer reads from the start.
    if (!hidden) list.current?.querySelector("article:last-of-type")?.scrollIntoView();
  }, [pending?.question, answers.length, hidden]);

  const send = async (question: string) => {
    question = question.trim();
    if (question.length < 3 || busy) return;
    setText("");
    setPending({ question, step: "Searching the contract", passages: [] });
    const previous = answers.slice(-3).map((a) => a.id);
    try {
      await ask(doc.id, question, previous, (e) => {
        if (e.kind === "done") {
          setAnswers((a) => [...a, e.data]);
          setPending(null);
          const first = e.data.points.find((p) => p.quotes.length);
          // On a wide screen the page scrolls to the evidence without being asked.
          if (first && window.innerWidth > 900) show(first.quotes, 0);
        } else if (e.kind === "failed") throw new Error(e.data.message);
        else
          setPending(
            (p) =>
              p && {
                ...p,
                step: e.kind === "step" ? describe(e.data) : p.step,
                passages: e.kind === "passages" ? e.data.items : p.passages,
              },
          );
      });
    } catch (e) {
      setPending((p) => ({
        question,
        step: "",
        passages: p?.passages ?? [],
        error: (e as Error).message,
      }));
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    send(text);
  };

  return (
    <div className="ask" hidden={hidden}>
      <div className="scroll" ref={list}>
        {!answers.length && !pending && (
          <div className="ideas">
            <p>Ask anything about this contract. Try one of these:</p>
            {IDEAS.map((q) => (
              <button key={q} onClick={() => send(q)}>
                {q}
              </button>
            ))}
          </div>
        )}
        {answers.map((a) => (
          <AnswerCard key={a.id} a={a} show={show} />
        ))}
        {pending && (
          <article className="answer">
            <h3>{pending.question}</h3>
            {pending.error ? (
              <p className="error" role="alert">
                {pending.error}{" "}
                <button className="link" onClick={() => send(pending.question)}>
                  <RotateCcw size={14} aria-hidden /> Try again
                </button>
              </p>
            ) : (
              <>
                <p className="step" aria-live="polite">
                  {pending.step}
                </p>
                <ul className="reading">
                  {pending.passages.slice(0, 5).map((p) => (
                    <li key={p.id}>
                      {p.where} <small>p.{p.page}</small>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </article>
        )}
      </div>
      <form onSubmit={submit}>
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={500}
          placeholder={answers.length ? "Ask a follow-up" : "What do you want to know?"}
          aria-label="Your question"
        />
        <button className="button" disabled={busy || text.trim().length < 3} aria-label="Ask">
          <CornerDownLeft size={17} />
        </button>
      </form>
    </div>
  );
}

function describe(s: { name: string; passages?: number; queries?: string[] }): string {
  if (s.name === "search")
    return s.queries && s.queries.length > 1
      ? `Looking again for: ${s.queries.slice(0, 3).join(", ")}`
      : "Searching the contract";
  if (s.name === "read") return `Reading ${s.passages} passages`;
  return "Checking every quote against the page";
}

function AnswerCard({ a, show }: { a: Answer; show: Show }) {
  return (
    <article className="answer">
      <h3>{a.question}</h3>
      {a.status === "not_in_contract" && <p className="absent">Not in this contract</p>}
      {a.status === "unverified" && (
        <p className="absent">
          An answer was drafted, but its quotes didn't match the contract, so it isn't shown. Try
          asking in a different way.
        </p>
      )}
      {a.status === "off_topic" && !a.points.length && (
        <p>That doesn't look like a question about this contract.</p>
      )}
      {a.points.map((p, i) => (
        <p key={i}>
          {p.text} <Cites quotes={p.quotes} show={show} />
        </p>
      ))}
      <Behind a={a} show={show} />
    </article>
  );
}

const STEP: Record<string, string> = { search: "Search", read: "Read", check: "Check" };

/** What was searched, what came back, and how each ranking scored it. */
function Behind({ a, show }: { a: Answer; show: Show }) {
  const [open, setOpen] = useState(false);
  const used = new Set(a.points.flatMap((p) => p.quotes.map((q) => q.passage)));
  const total = a.trace.reduce((s, t) => s + t.ms, 0);
  const first = a.points.flatMap((p) => p.quotes);
  return (
    <div className="behind">
      <button className="toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
        How this was found <ChevronDown size={14} aria-hidden />
      </button>
      {open && (
        <div>
          <div className="timing" aria-label={`Took ${(total / 1000).toFixed(1)} seconds`}>
            {a.trace.map((t, i) => (
              <span key={i} style={{ flexGrow: Math.max(t.ms, total * 0.04) }} data-step={t.step}>
                {STEP[t.step] ?? t.step} {(t.ms / 1000).toFixed(1)}s
              </span>
            ))}
          </div>
          <p>
            Searched for: {a.searches.map((q) => `"${q}"`).join(", ")}.
            {a.removed > 0 &&
              ` ${a.removed} unsupported point${a.removed > 1 ? "s were" : " was"} removed.`}
          </p>
          <table>
            <thead>
              <tr>
                <th>Passage</th>
                <th title="Position in the keyword ranking">Keyword</th>
                <th title="Position in the embedding ranking">Meaning</th>
                <th title="Cross-encoder relevance score">Rerank</th>
              </tr>
            </thead>
            <tbody>
              {a.passages.map((p) => (
                <tr key={p.id} data-used={used.has(p.id)}>
                  <td title={p.text}>
                    {p.where} <small>p.{p.page}</small>
                  </td>
                  <td>{p.keyword_rank ?? "none"}</td>
                  <td>{p.vector_rank ?? "none"}</td>
                  <td>{p.score?.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small">
            Highlighted rows were quoted. Answered by {a.model}, {a.tokens[0].toLocaleString()}{" "}
            tokens in, {a.tokens[1].toLocaleString()} out.
            {first.length > 0 && (
              <>
                {" "}
                <button className="link" onClick={() => show(first, 0)}>
                  Show all evidence
                </button>
              </>
            )}
          </p>
        </div>
      )}
    </div>
  );
}
