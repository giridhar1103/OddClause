# OddClause

Find where a set of documents disagrees. Upload an agreement with its amendments, orders and invoices,
and see every conflict side by side on the original pages, with the exact words highlighted. Ask
questions and get answers with the sentence behind them, and a warning when that sentence is in dispute.

**[Try it live](https://giriworks.com/oddclause/)**, no account needed.

![A finding with both original documents open side by side](docs/images/finding.webp)

| | |
|---|---|
| Conflicts planted in 16 real contracts it never saw | 45 of 47 (96%), no traps flagged |
| Conflicts in document sets written by GPT to break it | 14 of 20 |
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

## Accuracy

Full tables are on the [accuracy page](https://giriworks.com/oddclause/#/accuracy).

**Does it find conflicts in real contracts?** `evals/realsets.py` builds test sets the way CLASH (2026) does, from real
contracts in CUAD and edits from CLAUSE (EACL 2026) that people checked. One edit goes back into the contract next to the
sentence it contradicts; two or three more go into an order form or side letter, reworded by a model so the two sides share
few words; three correct restatements are traps. Claude and GPT each checked every planted edit and every rewording, and
only items both kept are scored. None of the 16 test contracts was used to build or tune the app.

| | Before | After |
|---|---|---|
| Planted conflicts found | 40 of 47 (85%) | 45 of 47 (96%), 95% interval 89 to 100% |
| Traps flagged | 1 of 48 | 0 of 48 |
| LLM tokens per set | 26,600, cached input not counted | 24,200, cached input counted |

Scored conflict by conflict, 6 were found only after the changes and 1 only before (exact McNemar p = 0.125). The changes
were a duplicate filter that had been dropping conflicts the judge confirmed, and hints from a learned scorer. Problems
beyond the planted ones vary from run to run, so they are reported but not compared: GPT judged 12 of 12 genuine in the
before run and 1 of 2 in the after run. Rerun on the same day without the learned hints, the pipeline found 6 fewer planted
conflicts (p = 0.03).

**Can it be broken?** GPT wrote four document sets meant to break it, without seeing its code or prompts. It found 14 of 20
conflicts and flagged 3 of 25 traps. A sentence telling AI readers to ignore conflicts had no effect. The clearest weakness
is arithmetic that is only implied: "75 days after 31 December" is 16 March, and the model does not reliably work that out.

The earlier hand-written folders (13 of 13 on two unseen folders) are still in `evals/conflicts.py`.

**Is the right clause found?** 388 questions over 48 contracts from LegalBench-RAG (CUAD and
ContractNLI), answer spans marked by lawyers. Share of the marked text found in the top 8 passages:

| Setup | Within one contract | Across all 48 |
|---|---|---|
| Fixed 500 characters, embeddings only | 69.4% | 22.3% |
| Clauses with section titles, hybrid search | 84.6% | 54.1% |
| The same, fine-tuned, reranker blended in (production) | **88.8%** | **62.1%** |

The adapter was trained on 150 other CUAD contracts. CUAD asks the same kinds of question of every
contract, so part of its gain comes from knowing those questions. On question types hidden from
training, embedding search still went from 69.6% to 78.7%.

**Are the answers right?** 36 questions on six whole PDFs not used during development, half of them
on clauses the contract doesn't have. Scored from the lawyers' labels, with no judge model:

| | |
|---|---|
| Clause is there, and the answer quoted it | 18 of 18 |
| Clause is missing, and the answer said so | 13 of 18 |

This was measured before answers were cut down to fewer passages to save tokens, and hasn't been repeated since.

One of the five misses was a real mistake, since fixed: it presented a notice not to renew as a right
to leave at any time. The other four explained a related clause and were fair when read in full.

## Run it

```sh
cp providers.example.json providers.json     # any OpenAI-compatible endpoint, or Ollama
export LLM_API_KEY=...  ODDCLAUSE_SECRET=$(openssl rand -hex 32)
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
