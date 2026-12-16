import { useEffect, useState } from "react";
import { api, type Evals, type RetrievalRow } from "./api";
import { Bar } from "./Home";
import { Footer, Header } from "./Shell";
import { readPrefs } from "./store";

const CHUNK: Record<string, string> = {
  fixed: "Every 500 characters",
  recursive: "Recursive, up to 500 characters",
  paragraph: "Grouped paragraphs",
  clause: "By clause",
};
const MODE: Record<string, string> = {
  bm25: "Keywords (BM25)",
  dense: "Embeddings",
  hybrid: "Both, merged by rank",
  rerank: "Both, then reranker decides",
  fused: "Both, reranker blended in",
};

export function Accuracy() {
  const [data, setData] = useState<Evals | null>(null);
  const [scope, setScope] = useState<"contract" | "corpus">("contract");
  const [error, setError] = useState("");
  useEffect(() => {
    api.evals()
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);
  const r = data?.retrieval;
  const rows = (r?.results ?? []).filter((x) => x.scope === scope);
  const label = (x: RetrievalRow) => CHUNK[x.chunking] +
    (x.context ? " + section titles" : "") +
    (x.tuned ? " + fine-tuning" : "");
  const groups = [...new Set(rows.map(label))];
  const best = Math.max(0, ...rows.map((x) => x.all.recall[3]));
  useEffect(() => { document.documentElement.dataset.theme = readPrefs().dark ? "dark" : "light"; }, []);
  const pick = (chunking: string, context: boolean, mode: string) =>
    rows.find(
      (x) => !x.tuned && x.chunking === chunking && x.context === context && x.mode === mode,
    )?.all
      .recall[3];

  const tuned = rows.find((x) => x.tuned && x.mode === "hybrid")?.all.recall[3] ?? 0;
  const gain = Math.round(tuned - (pick("clause", true, "hybrid") ?? 0));
  const size = (chunking: string) => rows.find((x) => x.chunking === chunking)?.mean_chars;

  return (
    <>
      <Header />
      <main className="accuracy">
        <h1>How accurate is it?</h1>
        <p className="lead">
          Three things can go wrong: a conflict is missed or imagined, the right clause isn't found, or an answer
          says something the clause doesn't. Each is tested separately.
        </p>
        {error && <p className="error">{error}</p>}

        {data?.conflicts && (
          <section>
            <h2>Are the conflicts real?</h2>
            <p>
              {data.conflicts.folders} folders with {data.conflicts.documents} documents were written with conflicts and traps
              planted in them. A trap looks like a conflict and isn't one: 60 months and five years, or 5.2 metres and 17 feet.
              Nothing in the app was tuned on these folders.
            </p>
            <dl className="figures">
              {data.conflicts.summary.map((s) => (
                <div key={s.label}><dt>{s.label}</dt><dd>{s.value}</dd><small>{s.note}</small></div>
              ))}
            </dl>
            {data.conflicts.review && data.conflicts.review.length > 0 && (
              <><h3>What this showed</h3><ul className="notes">{data.conflicts.review.map((x) => <li key={x}>{x}</li>)}</ul></>
            )}
            <details>
              <summary>Every conflict and trap</summary>
              <div className="wide"><table>
                <thead><tr><th>Folder</th><th>Kind</th><th>What was planted</th><th>App</th></tr></thead>
                <tbody>{data.conflicts.rows.map((x, i) => (
                  <tr key={i}><td>{x.folder}</td><td>{x.kind}</td><td>{x.what}</td><td className={x.ok ? "" : "miss"}>{x.got}</td></tr>
                ))}</tbody>
              </table></div>
            </details>
          </section>
        )}

        {data?.answers && (
          <section>
            <h2>Are the answers right?</h2>
            <p>
              {data.answers.questions} questions on contracts the app had not been tuned on, half
              of them on things the contract doesn't contain. An answer counts as right only if
              it quotes the clause the lawyers marked, or correctly says there isn't one.
            </p>
            <dl className="figures">
              {data.answers.summary.map((s) => (
                <div key={s.label}>
                  <dt>{s.label}</dt>
                  <dd>{s.value}</dd>
                  <small>{s.note}</small>
                </div>
              ))}
            </dl>
            {data.answers.review && (
              <>
                <h3>What went wrong</h3>
                <ul className="notes">
                  {data.answers.review.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </>
            )}
            <details>
              <summary>Every question and result</summary>
              <div className="wide">
                <table>
                  <thead>
                    <tr>
                      <th>Contract</th>
                      <th>Question</th>
                      <th>Lawyers' label</th>
                      <th>App</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.answers.rows.map((x, i) => (
                      <tr key={i}>
                        <td>{x.contract}</td>
                        <td>{x.question}</td>
                        <td>{x.expected}</td>
                        <td className={x.ok ? "" : "miss"}>{x.got}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </section>
        )}

        {r && (
          <section>
            <h2>Is the right clause found?</h2>
            <p>
              {r.questions} questions over {r.contracts} contracts from LegalBench-RAG. The score is
              the share of the marked text that appears in the top 8 passages. This runs on the
              server's own CPU and uses no language model.
            </p>
            <div className="switch" role="group" aria-label="Search scope">
              <button aria-pressed={scope === "contract"} onClick={() => setScope("contract")}>
                Within one contract
              </button>
              <button aria-pressed={scope === "corpus"} onClick={() => setScope("corpus")}>
                Across all {r.contracts}
              </button>
            </div>
            <div className="wide">
              <table className="matrix">
                <thead>
                  <tr>
                    <th>Splitting</th>
                    {Object.values(MODE).map((m) => (
                      <th key={m}>{m}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {groups.map((g) => (
                    <tr key={g}>
                      <th>{g}</th>
                      {Object.keys(MODE).map((m) => {
                        const x = rows.find((y) => label(y) === g && y.mode === m);
                        const v = x?.all.recall[3];
                        return (
                          <td
                            key={m}
                            data-live={x?.tuned && m === "fused"}
                            style={
                              v === undefined
                                ? undefined
                                : { ["--heat" as string]: Math.max(0, (v - best + 45) / 45) }
                            }
                            title={x && `Precision ${x.all.precision[3]}%`}
                          >
                            {v === undefined ? "not run" : `${v.toFixed(1)}%`}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="small">The outlined cell is what the app uses.</p>
            <h3>What this showed</h3>
            <ul className="notes">
              {scope === "contract" ? (
                <>
                  <li>
                    Splitting by clause helps far more than any search trick:{" "}
                    {pick("clause", true, "hybrid")?.toFixed(0)}% against{" "}
                    {pick("fixed", false, "hybrid")?.toFixed(0)}% with the same search. Part of that
                    gain is size, since clauses are longer than 500 characters and 8 of them cover
                    more text.
                  </li>
                  <li>
                    Fine-tuning adds about {gain} more points. Some of that comes from training on
                    the same kinds of question, which the next section separates out.
                  </li>
                  <li>
                    After fine-tuning, embeddings alone score highest here. The app still blends all
                    three, because on 40 other contracts kept for choosing settings the blend was
                    slightly ahead at 10 passages (94.5% against 93.6%), which is how many the app
                    reads.
                  </li>
                  <li>
                    Without fine-tuning, grouped paragraphs score slightly higher, but by reading more text for each question:{" "}
                    {size("paragraph")} characters a passage against {size("clause")}.
                  </li>
                  <li>
                    Letting the reranker decide alone makes results worse. Blended with the first
                    ranking it is level at 8 passages and about one point better at 4.
                  </li>
                </>
              ) : (
                <>
                  <li>
                    Adding the contract name and section title to each passage lifts search across
                    contracts from {pick("clause", false, "hybrid")?.toFixed(0)}% to{" "}
                    {pick("clause", true, "hybrid")?.toFixed(0)}%. The name comes from the file name
                    in this benchmark.
                  </li>
                  <li>
                    For context, on the same two datasets the original LegalBench-RAG paper reports
                    43% for its best setup at 8 passages, and StrucChunk (2026) reports 52%. Those
                    runs searched a larger pool that also held merger agreements and privacy
                    policies, and split the text differently, so treat this as a rough guide. Compare
                    them with the rows without fine-tuning, because the adapter learned from the
                    same kind of questions.
                  </li>
                </>
              )}
            </ul>
          </section>
        )}

        {data?.adapter && (
          <section>
            <h2>Does fine-tuning help?</h2>
            <p>
              A small adapter on top of the embedding model was trained with PyTorch on{" "}
              {data.adapter.train_questions.toLocaleString()} labelled questions from{" "}
              {data.adapter.train_contracts} other contracts. Scores are for embedding search alone,
              top 8 passages.
            </p>
            {data.adapter.rows.map((x) => (
              <div className="pair" key={x.test}>
                <h3>
                  {x.test} <small>{x.questions} questions</small>
                </h3>
                <Bar label="Before" value={x.before.dense[2]} />
                <Bar label="After" value={x.after.dense[2]} strong />
              </div>
            ))}
          </section>
        )}

        <section>
          <h2>Known limits</h2>
          <ul className="notes">
            <li>English contracts only. Scanned pages work, but poor scans lose words.</li>
            <li>
              Tables with ruled lines are read cell by cell. Tables without lines are read as text, so their columns can be
              mixed up.
            </li>
            <li>
              Comparison clauses come from US public company filings. They show what is common there,
              not what is fair.
            </li>
            <li>
              A quote check proves the words are on the page. It can't prove the plain-language
              summary of them is right, which is why every answer links to the source.
            </li>
          </ul>
        </section>
      </main>
      <Footer />
    </>
  );
}
