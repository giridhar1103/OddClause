import { useEffect, useState } from "react";
import { api, type Evals, type RetrievalRow } from "./api";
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
        <h1>Evaluation</h1>
        <p className="lead">
          Evaluation of conflict detection, retrieval and question answering. Benchmarks, protocols, intervals and known
          limitations; code in the <a href="https://github.com/giridhar1103/OddClause/tree/main/evals">evals</a> folder.
        </p>
        {error && <p className="error">{error}</p>}

        {data?.realsets && <RealContracts r={data.realsets} />}

        {data?.conflicts && (
          <section>
            <h3>Earlier benchmark: hand-written folders</h3>
            <p>
              {data.conflicts.folders} folders, {data.conflicts.documents} documents, written with planted conflicts and traps
              (equal values in other units, stated exceptions). Superseded by the real-contract benchmark above.
            </p>
            <dl className="figures">
              {data.conflicts.summary.map((s) => (
                <div key={s.label}><dt>{s.label}</dt><dd>{s.value}</dd><small>{s.note}</small></div>
              ))}
            </dl>
            {data.conflicts.review && data.conflicts.review.length > 0 && (
              <><ul className="notes">{data.conflicts.review.map((x) => <li key={x}>{x}</li>)}</ul></>
            )}
            <details>
              <summary>All items</summary>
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
            <h2>Question answering</h2>
            <p>
              {data.answers.questions} questions on six held-out CUAD contracts; half concern clauses the contract does not
              contain. Correct means the answer cites the annotated clause, or reports that none exists. Scored against the
              CUAD annotations, without a model judge.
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
                <h3>Error analysis</h3>
                <ul className="notes">
                  {data.answers.review.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </>
            )}
            <details>
              <summary>All questions</summary>
              <div className="wide">
                <table>
                  <thead>
                    <tr>
                      <th>Contract</th>
                      <th>Question</th>
                      <th>Annotation</th>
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
            <h2>Retrieval</h2>
            <p>
              {r.questions} queries over {r.contracts} contracts from LegalBench-RAG (CUAD and ContractNLI). Recall@8: share
              of the gold span text contained in the top 8 passages. No LLM is involved.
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
            <p className="small">Outlined: production configuration.</p>
            <h3>Observations</h3>
            <ul className="notes">
              {scope === "contract" ? (
                <>
                  <li>
                    Chunking dominates: clause chunks {pick("clause", true, "hybrid")?.toFixed(1)}% against fixed 500-character
                    chunks {pick("fixed", false, "hybrid")?.toFixed(1)}%, same search. Partly a length effect: clauses are longer,
                    so 8 of them cover more text.
                  </li>
                  <li>
                    Query adapter: +{gain} points. Part of this reflects in-distribution question types; see Query adapter.
                  </li>
                  <li>
                    With the adapter, dense retrieval alone scores highest here. Production uses the blend, selected on a
                    40-contract validation split at k = 10 (94.5% against 93.6%), the depth the app reads.
                  </li>
                  <li>
                    Without the adapter, paragraph chunks score slightly higher at a larger mean length ({size("paragraph")} against{" "}
                    {size("clause")} characters).
                  </li>
                  <li>
                    Reranker alone lowers recall; blended with the first-stage rank it is level at k = 8 and about 1 point
                    higher at k = 4.
                  </li>
                </>
              ) : (
                <>
                  <li>
                    Contract name and section title prepended to each passage: {pick("clause", false, "hybrid")?.toFixed(1)}% to{" "}
                    {pick("clause", true, "hybrid")?.toFixed(1)}% across contracts. Names come from file names in this benchmark.
                  </li>
                  <li>
                    Reference points: LegalBench-RAG reports 43% at k = 8 and StrucChunk (2026) 52% on these two datasets,
                    with a larger corpus and different chunking; not directly comparable. Compare against rows without the
                    adapter.
                  </li>
                </>
              )}
            </ul>
          </section>
        )}

        {data?.adapter && (
          <section>
            <h2>Query adapter</h2>
            <p>
              Linear adapter on query embeddings, trained in PyTorch on {data.adapter.train_questions.toLocaleString()}{" "}
              questions from {data.adapter.train_contracts} disjoint contracts. Dense retrieval, recall@8.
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
          <h2>Limitations</h2>
          <ul className="notes">
            <li>Planted conflicts are single-sentence edits, and companion documents are model-generated. Conflicts between
              independently drafted documents may be harder.</li>
            <li>Benchmark labels were validated by two LLMs, not by lawyers.</li>
            <li>The learned pair scorer is trained on CLAUSE-derived pairs, the same edit process as the planted conflicts,
              which may favour it on this benchmark.</li>
            <li>One run per configuration; LLM outputs vary between runs. Differences are reported only from same-day paired runs.</li>
            <li>Implied arithmetic (dates derived from periods, percentages of other amounts) is not computed in code.</li>
            <li>English only. OCR quality limits scanned pages. Tables without ruled lines are detected from column
              alignment and can merge columns in irregular layouts.</li>
            <li>Quote verification establishes that cited words exist on the page, not that the summary of them is correct.</li>
          </ul>
        </section>
      </main>
      <Footer />
    </>
  );
}


const one = (x: number) => (x * 100).toFixed(1);
const ci = (x?: number[]) => (x ? `${one(x[0])} to ${one(x[1])}` : "");

/** Conflict detection on held-out real contracts, in the layout of an evaluation report. */
function RealContracts({ r }: { r: NonNullable<Evals["realsets"]> }) {
  const [all, setAll] = useState(false);
  const shown = all ? r.rows : r.rows.filter((x) => x.before !== x.after || !x.after);
  const rows: [string, string, string, number, number[] | undefined][] = [
    ["Recall", "Real contracts", `${r.planted} conflicts`, r.found.after / r.planted, r.ci.after],
    ["False-positive rate", "Real contracts", `${r.trap_n} traps`, r.traps_hit.after / r.trap_n, r.ci.traps_after],
    ...(r.redteam ? [
      ["Recall", "Adversarial sets", `${r.redteam.planted} conflicts`, r.redteam.found / r.redteam.planted, r.ci.redteam] as [string, string, string, number, number[] | undefined],
      ["False-positive rate", "Adversarial sets", `${r.redteam.traps} traps`, r.redteam.traps_hit / r.redteam.traps, r.ci.redteam_traps] as [string, string, string, number, number[] | undefined],
    ] : []),
  ];
  return (
    <section>
      <h2>Conflict detection</h2>
      <p>Held-out evaluation, run {r.run_at}. Exact Clopper-Pearson 95% intervals.</p>
      <div className="wide"><table className="report">
        <thead><tr><th>Metric</th><th>Benchmark</th><th>n</th><th>Score</th><th>95% CI</th></tr></thead>
        <tbody>{rows.map(([m, b, n, v, c]) => <tr key={m + b}><td>{m}</td><td>{b}</td><td>{n}</td><td className="num">{one(v)}%</td><td className="num">{ci(c)}</td></tr>)}
          <tr><td>LLM tokens per set</td><td>Real contracts</td><td>{r.sets} sets</td><td className="num">{r.after.tokens_per_set.toLocaleString("en-US")}</td><td /></tr>
        </tbody></table></div>

      <h3>Protocol</h3>
      <dl className="protocol">
        <div><dt>Documents</dt><dd>{r.sets} contracts from CUAD, 6k to 26k characters, test split by file-name hash. Development used separate practice splits.</dd></div>
        <div><dt>Conflicts</dt><dd>Human-validated in-text edits from CLAUSE (EACL 2026). Per set, one reinserted into the contract and two or three restated in a generated companion document (order form, side letter, statement of work, purchase order or term summary), reworded to minimise overlap.</dd></div>
        <div><dt>Traps</dt><dd>Three faithful restatements of other clauses per set, in the companion document.</dd></div>
        <div><dt>Labels</dt><dd>Edits and restatements judged independently by Claude Sonnet 5.5 and GPT-5.6; only agreed items are scored.</dd></div>
        <div><dt>Matching</dt><dd>Found when one finding cites both gold spans (word overlap at least 0.5).</dd></div>
        <div><dt>Adversarial sets</dt><dd>Written by GPT-5.6 to defeat the detector, without access to its code or prompts; generated after the configuration was frozen.</dd></div>
      </dl>

      <h3>Results by configuration</h3>
      <div className="wide"><table className="report">
        <thead><tr><th>Configuration</th><th>Recall</th><th>95% CI</th><th>Traps flagged</th><th>Tokens per set</th></tr></thead>
        <tbody>
          <tr><td>Baseline</td><td className="num">{r.found.before}/{r.planted}</td><td className="num">{ci(r.ci.before)}</td><td className="num">{r.traps_hit.before}/{r.trap_n}</td><td className="num">{r.before.tokens_per_set.toLocaleString("en-US")} *</td></tr>
          <tr><td>Current</td><td className="num">{r.found.after}/{r.planted}</td><td className="num">{ci(r.ci.after)}</td><td className="num">{r.traps_hit.after}/{r.trap_n}</td><td className="num">{r.after.tokens_per_set.toLocaleString("en-US")}</td></tr>
        </tbody></table></div>
      <p className="small">Paired by conflict: {r.only_after} found only by the current configuration, {r.only_before} only by the baseline (exact McNemar p = {r.p.toFixed(3)}). * Excludes cached input tokens.</p>

      {r.review.length > 0 && <><h3>Notes</h3><ul className="notes">{r.review.map((x) => <li key={x}>{x}</li>)}</ul></>}

      <h3>{all ? "All planted conflicts" : "Discordant and missed conflicts"}</h3>
      <div className="wide">
        <table className="matrix"><thead><tr><th>Contract</th><th>Type</th><th>Span A</th><th>Span B</th><th>Baseline</th><th>Current</th></tr></thead>
          <tbody>{shown.map((x, i) => (
            <tr key={i}><th>{x.contract}</th><td>{x.how === "inside" ? "intra-document" : "cross-document"}</td><td>{x.a}</td><td>{x.b}</td>
              <td className={x.before ? "" : "miss"}>{x.before ? "found" : "missed"}</td><td className={x.after ? "" : "miss"}>{x.after ? "found" : "missed"}</td></tr>
          ))}</tbody></table>
      </div>
      <button className="link" onClick={() => setAll(!all)}>{all ? "Show discordant and missed only" : `Show all ${r.rows.length}`}</button>
    </section>
  );
}

export function Bar({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return <span className={`bar-row ${strong ? "strong" : ""}`}><span>{label}</span><span className="track"><span style={{ width: `${value}%` }} /></span><b>{Math.round(value)}%</b></span>;
}
