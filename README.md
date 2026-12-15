# ClauseLight

Upload a contract, ask about it in plain words, and see the exact sentence behind every answer
highlighted on the page. When the contract doesn't cover something, it says so.

Live: https://api.giriworks.com/clauselight/

It runs on a four core server with no GPU. Parsing, embedding, search and reranking are all local.
Only the final reading step calls a language model, and which one is a line of configuration.

## How a question is answered

```
PDF -> text with positions -> clauses -> vectors + keyword index        (once per upload)

question -> search -> read -> check -> answer with highlighted quotes
              ^        |        |
              |        |        +-- a quote or number isn't in the contract: redo, then drop
              +--------+-- needs more, or is about to say "not in this contract"
```

| Step | What it does | Where |
|---|---|---|
| Parse | Text layer by PDFium, character by character, so any span maps back to boxes on the page. Scanned pages go through Tesseract. Headers and footers are removed. | `pdf.py` |
| Chunk | Follows the contract's own numbering, even when it runs inline. Each passage carries its section path. | `chunking.py` |
| Embed | bge-small, int8, ONNX Runtime, stored in pgvector. Questions pass through an adapter fine-tuned on contracts. | `models.py` |
| Retrieve | BM25 and vectors merged by reciprocal rank fusion, then a small cross-encoder is blended in. | `retrieval.py`, `search.py` |
| Answer | A LangGraph flow: search, read, search again if needed, check, redraft once. Structured output. | `answer.py` |
| Verify | Every quote must exist in the contract, and every number must appear in a cited passage. Failed points are redone, then removed. | `verify.py` |
| Key terms | A 16 item checklist, each entry with evidence, compared with clauses from 510 public contracts. | `terms.py` |
| Serve | FastAPI with streamed progress, a React page viewer, and an MCP server for other assistants. | `api.py`, `mcp_server.py` |

Every run is traced with OpenTelemetry to Arize Phoenix. Traces hold timings and counts, never
contract text.

## Accuracy

Full tables are on the [accuracy page](https://api.giriworks.com/clauselight/#/accuracy).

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

One of the five misses was a real mistake, since fixed: it presented a notice not to renew as a right
to leave at any time. The other four explained a related clause and were fair when read in full.

## Run it

```sh
cp providers.example.json providers.json     # any OpenAI-compatible endpoint, or Ollama
export LLM_API_KEY=...  CLAUSELIGHT_SECRET=$(openssl rand -hex 32)
docker compose up --build
docker compose exec app python -m clauselight.library   # comparison clauses, about 5 minutes
docker compose exec app python -m clauselight.seed      # three sample contracts
```

Then open http://localhost:8060.

## Tests and evals

```sh
pytest                          # set CLAUSELIGHT_TEST_DB to include the API tests
python -m evals.retrieval       # every chunking and search setup, local, no language model
python -m evals.answers         # whole PDFs, end to end, scored against lawyers' labels
python -m evals.adapter         # fine-tune and measure the question adapter (needs PyTorch)
```

CI runs the tests and the retrieval benchmark, and fails if recall drops below the recorded floor.

## Privacy and safety

- Uploads belong to an anonymous browser session and are deleted after 24 hours, with their text,
  vectors and answers.
- Contract text is treated as untrusted. The model has no tools, and instructions inside a contract
  are read as contract text.
- Questions and uploads have daily limits per visitor and for the whole site.
- The passages needed for a question are sent to the configured model provider. Choose one whose
  terms suit the documents you upload, or run a local model.

This explains what a contract says. It is not legal advice.

## Data

[CUAD](https://www.atticusprojectai.org/cuad) by The Atticus Project (CC BY 4.0),
[ContractNLI](https://stanfordnlp.github.io/contract-nli/) (CC BY 4.0) and
[LegalBench-RAG](https://github.com/zeroentropy-ai/legalbenchrag).
