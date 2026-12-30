# OddClause

Find where a set of documents disagrees. Upload an agreement with its amendments, orders and invoices,
and see every conflict side by side on the original pages, with the exact words highlighted. Ask
questions and get answers with the sentence behind them, and a warning when that sentence is in dispute.

**[Try it live](https://giriworks.com/oddclause/)**, no account needed.

![A finding with both original documents open side by side](docs/images/finding.webp)

| | |
|---|---|
| Conflict recall, 16 held-out real contracts | 95.7% (45/47), 0/48 traps flagged |
| Conflict recall, adversarial sets | 70.0% (14/20), 3/25 traps flagged |
| Right clause in the top 8 passages | 88.8%, against 69.4% for plain vector search |
| LLM tokens for an 18 page document | about 24,000, down from about 180,000 |

**Built with** Python, FastAPI, PostgreSQL and pgvector, LangGraph, MCP, ONNX Runtime, PyTorch, OpenTelemetry, React and
TypeScript.

It runs on a four core server with no GPU. Parsing, layout, embedding, contradiction screening, search,
reranking, arithmetic, dates and units are all local. A language model is called only to line statements
up, judge the doubtful ones and write answers, and which model is a line of configuration.

## How a conflict is found

![The seven stages with their models, counts and timings](docs/images/pipeline.webp)

```
PDF -> words with positions -> layout blocks -> clauses -> statements (by rules, no LLM)
                                                               |
     NLI screen       <- local DeBERTa-v3: which statements could contradict each other
            |
     align by matter  <- LLM, one sheet for the whole set, answers mostly in numbers
            |
     verify           <- LLM judge: sees the text around every source and tries to prove the conflict wrong
            |
     code             <- finds each quote on the page, recompares the values, checks who prevails
            |
     finding -> your decision -> history you can undo
```

The first version used the LLM to extract statements and to compare them pair by pair. An 18 page document
cost about 180,000 tokens. The same file now costs about 24,000, counted the same way.

Four rules shape it:

- **The model never gives coordinates.** It quotes words. The app knows where each word is on the page.
- **Code has the last word on plain values.** 72 hours is three days, and a column adds up or it doesn't.
- **Newer doesn't mean right.** A document prevails only if one of them says so, and that sentence is quoted.
- **Nothing is hidden.** Differences that turned out to be fine are listed with the reason.

| Part | What it does | Where |
|---|---|---|
| Read | Text by PDFium, word by word, correct under rotation and cropping. Scans go through Tesseract. Tables are kept cell by cell. | `pdf.py` |
| Layout | Headings, paragraphs, lists, figures and tables, including tables without ruled lines. No model. | `layout.py` |
| Split | Follows the document's own numbering, even when it runs inline. | `chunking.py` |
| Statements | One rule or value each, with its amounts, conditions and place on the page, taken out by rules. Names for the same party are joined. | `claims.py` |
| Values | Amounts, dates, periods and measures, compared with units. Column totals. Sums in answers. | `values.py` |
| Conflicts | The pipeline above, run only for what is new when a document is added. | `conflicts.py` |
| Without a model | Copies, versions, missing attachments, amendments without their agreement, wrong totals. | `structure.py` |
| Search | BM25 and pgvector merged by rank, a cross-encoder blended in, and a question adapter fine-tuned on contracts. | `retrieval.py`, `search.py` |
| Answers | A LangGraph flow: search, read, search again if needed, check every quote and number, redraft once. | `answer.py` |
| Probes | "What disagrees with this?", checking a pasted text, and asking about a drawn box. | `probe.py` |
| Review | Decisions with undo, findings reopened by new evidence, what-if without a document, private copies, reports. | `workspace.py`, `report.py` |
| Jobs | A queue in PostgreSQL. Interrupted work resumes, and a batch of files is compared once. | `ingest.py` |
| Accounting | Time, items and tokens for every stage, and a daily allowance per visitor and for the site. | `runs.py` |
| Serve | FastAPI, a React workspace, and an MCP server so other assistants can list conflicts. | `api.py`, `mcp_server.py` |

Every run is traced with OpenTelemetry to Arize Phoenix. Traces hold timings and counts, never document
text.

## Evaluation

Interactive tables: [accuracy page](https://giriworks.com/oddclause/#/accuracy). Intervals are exact Clopper-Pearson 95%
intervals unless stated otherwise.

| Task | Benchmark | n | Metric | Score | 95% CI |
|---|---|---|---|---|---|
| Conflict detection | Real contracts, held-out | 47 conflicts | Recall | 95.7% | 85.5 to 99.5 |
| | | 48 traps | False-positive rate | 0.0% | 0.0 to 7.4 |
| Conflict detection | Adversarial sets, held-out | 20 conflicts | Recall | 70.0% | 45.7 to 88.1 |
| | | 25 traps | False-positive rate | 12.0% | 2.5 to 31.2 |
| Retrieval | LegalBench-RAG, CUAD and ContractNLI | 388 queries | Recall@8 | 88.8% | |
| Question answering | CUAD, 6 whole contracts | 18 present | Correct, with cited clause | 100% | 81.5 to 100 |
| | | 18 absent | Correctly reported absent | 72.2% | 46.5 to 90.3 |

### Conflict detection on real contracts

Protocol (`evals/realsets.py`), following the construction used by CLASH (2026):

- **Documents.** 16 contracts from CUAD, 6k to 26k characters, assigned to the test split by hash of the file name.
  Practice splits (7 contracts, and 8 contracts of 26k to 70k characters) were used for all development.
- **Conflicts.** Human-validated in-text edits from CLAUSE (Roy Choudhury et al., EACL 2026). Per set, one edit is
  reinserted into the contract (intra-document) and two or three are restated in a generated companion document: an order
  form, side letter, statement of work, purchase order or term summary (cross-document), reworded to minimise overlap.
- **Traps.** Three faithful restatements per set of other contract clauses, in the companion document.
- **Label validation.** Claude Sonnet 5.5 and GPT-5.6 independently judged whether each edit is a contradiction under
  the CLASH taxonomy and whether each restatement preserved its meaning. Items are retained only on agreement: 47 of 55
  test conflicts. Agreement on edits 93% (Cohen's κ = 0.55).
- **Matching.** A conflict counts as found when one finding cites both gold spans (word overlap of at least 0.5).
- **Comparison.** Paired by conflict, exact McNemar test.

| Configuration | Recall | Traps flagged | LLM tokens per set |
|---|---|---|---|
| Baseline | 85.1% (40/47), CI 71.7 to 93.8 | 1/48 | 26.6k \* |
| Current: duplicate-filter fix, learned hints | 95.7% (45/47), CI 85.5 to 99.5 | 0/48 | 24.2k |

\* Excludes cached input tokens; the current figure includes them.

Discordant pairs 6 to 1 in favour of the current configuration (McNemar p = 0.125). A same-day run without the learned
hints: 6 to 0 (p = 0.031). Findings beyond the planted conflicts were judged by GPT-5.6: 12 of 12 genuine in the baseline
run, 1 of 2 in the current run. Their number varies between runs of one configuration, so they are not used to compare.

### Adversarial evaluation

GPT-5.6 generated document sets intended to defeat the detector, without access to its code or prompts: conflicts
hidden behind units, implied dates, defined terms, tables, aliases and buried exceptions; traps that only look like
conflicts; one sentence instructing an AI reader to ignore conflicts. Four sets were generated after the configuration
was frozen and not inspected before scoring.

| Missed (6 of 20) | Count |
|---|---|
| Implied arithmetic (percentages, derived amounts) | 2 |
| Defined term used with a different meaning | 1 |
| Incorrect cross-reference | 1 |
| Change made without the form the agreement requires | 1 |
| Periods stated in different units (24 hours against two days) | 1 |

The prompt-injection sentence had no observable effect on findings.

### Ablations

Development splits only. Recall is on planted conflicts.

| Variant | Recall, variant vs control | LLM tokens | Status |
|---|---|---|---|
| Screening returns only clashing groups | 14/17 vs 17/17 | -18% | Rejected |
| Second screening pass in a different order | 19/22 vs 18/22 | +158% | Rejected |
| One group per judge call | 7/7 vs 6/6 (3 sets, stopped early) | +128% | Rejected |
| Overlapping sheets for long documents | 15/22 vs 18/22 (p = 0.25) | -8% | Rejected |
| Prompted date arithmetic (adversarial practice sets) | no gain observed | | Rejected |
| Fine-tuned DeBERTa-v3 cross-encoder | not completed within the CPU budget | | Deferred |
| Learned pair scorer for hints (test split, same day) | 45/47 vs 39/47 (p = 0.031) | +12% | Adopted |

On held-out sentence pairs from CLAUSE and ContractNLI, the learned pair scorer reaches AUROC 0.89 against 0.72 for the
DeBERTa-v3 NLI model alone, and 0.96 against 0.64 on contradictions versus similar unrelated clauses.

### Retrieval

388 queries over 48 contracts from LegalBench-RAG (CUAD and ContractNLI). Recall@8: share of the gold span text retrieved
in the top 8 passages.

| Configuration | Single contract | All 48 contracts |
|---|---|---|
| Fixed 500-character chunks, dense only | 69.4% | 22.3% |
| Clause chunks with section titles, hybrid | 84.6% | 54.1% |
| Plus query adapter and blended reranker (production) | **88.8%** | **62.1%** |

The query adapter was trained on 150 disjoint CUAD contracts. On question types withheld from training, dense recall@8
rose from 69.6% to 78.7%.

### Question answering

36 questions on six whole contracts not used in development, half about clauses the contract does not contain. Scored
against the CUAD annotations; no model judge. Measured before answer context was reduced to fewer passages; not re-run
since.

### Limitations

- Planted conflicts are edits of single sentences, and companion documents are model-generated. Conflicts that arise
  between independently drafted documents may be harder.
- Labels were validated by two LLMs, not by lawyers.
- The learned scorer is trained on CLAUSE-derived pairs from disjoint contracts. Its training distribution matches the
  planted conflicts, which may favour it on this benchmark.
- One run per configuration. LLM outputs vary between runs; only same-day paired comparisons are reported as differences.
- Implied arithmetic is not computed in code.

## Run it

```sh
cp providers.example.json providers.json     # Claude, OpenAI, any compatible endpoint, or Ollama
export ANTHROPIC_API_KEY=...  ODDCLAUSE_SECRET=$(openssl rand -hex 32)
docker compose up --build
docker compose exec app python -m oddclause.library   # comparison clauses, about 5 minutes
docker compose exec app python -m oddclause.seed      # sample sets, uses the model
```

Then open http://localhost:8060.

## Tests and evals

```sh
pytest                          # set ODDCLAUSE_TEST_DB to include the API tests
python -m evals.retrieval       # every chunking and search setup, local, no language model
python -m evals.realsets build  # conflicts planted in real CUAD contracts (one model call per set)
python -m evals.realsets validate review   # a second vendor's model checks the answer key
python -m evals.realsets run NAME test     # run and score; compare A B for a paired test
python -m evals.redteam write 4  # document sets written by GPT to break the detector
python -m evals.pairscore       # train the learned clash scorer on CLAUSE and ContractNLI pairs
python -m evals.conflicts       # planted conflicts and traps in hand-written folders
python -m evals.answers         # whole PDFs, end to end, scored against lawyers' labels
python -m evals.adapter         # fine-tune and measure the question adapter (needs PyTorch)
```

CI runs the tests and the retrieval benchmark, and fails if recall drops below the recorded floor.

## Privacy and safety

- Uploads belong to an anonymous browser session and are deleted after 24 hours, with their text,
  vectors, claims, findings and answers. Deleting one document removes what depended on it at once.
- Document text is treated as untrusted. The model has no tools, and instructions inside a document
  are read as document text.
- Questions and uploads have daily limits per visitor and for the whole site.
- The passages needed for a question are sent to the configured model provider. Choose one whose
  terms suit the documents you upload, or run a local model.

This explains what documents say. It is not legal advice.

## Data

[CUAD](https://www.atticusprojectai.org/cuad) by The Atticus Project (CC BY 4.0),
[ContractNLI](https://stanfordnlp.github.io/contract-nli/) (CC BY 4.0) and
[LegalBench-RAG](https://github.com/zeroentropy-ai/legalbenchrag).
