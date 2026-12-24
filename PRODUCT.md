# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Primary: people who sign, pay or manage work from more than one document at once. Agencies and freelancers checking a
statement of work against a master agreement before invoicing; office and property managers reconciling a lease with its
amendment, building rules and rent statement; buyers and operations teams comparing a purchase agreement, order
confirmation and data sheet. They arrive with a small set of PDFs (2 to 10) and want to know, quickly, where the papers
disagree.

Secondary (confirmed): hiring managers and engineers evaluating the author for AI-engineer roles. They read past the product
pitch for the engineering: pipeline, retrieval and evaluation method, measured results, MCP access.

## Product Purpose
OddClause reads a whole set of business documents (contract, amendment, order form, invoice, policy), finds where amounts,
dates and duties contradict each other, and shows both original pages side by side with the exact sentences marked. It also
answers questions about the set with a citation on every point. Success: a visitor uploads an agreement and its amendment
and within about a minute sees whether they still match, with evidence they can check on the page.

## Positioning
Evidence before verdicts. Every finding and answer is tied to exact quotes that are located on the original page image;
quotes that are not found on the page are thrown away, numbers are compared by code, and a newer document only overrides an
older one when its own words say so. Small local models do the reading and screening; an LLM is used only for the judgement
step, and the whole system is measured on held-out public benchmarks with the misses published.

## Operating Context
Visitors come from the author's portfolio (giriworks.com) or a direct link. No account: up to 10 PDFs of 80 pages, deleted
after 24 hours. Live sample sets (Harbor Lane website project, a lease set, a canning-line purchase set, public filings)
let anyone see real results without uploading. The landing page is served at giriworks.com/oddclause/ through a Cloudflare
Pages proxy; the app runs on one server with daily usage caps shown in the header.

## Capabilities and Constraints
- Conflict finding across a set (contradictions, numbers that differ, out-of-date terms), with severity and review states.
- Ask: streamed answers with citations; Fact check: paste text, each sentence comes back supported, contradicted or not
  covered; Timeline of how terms moved; Area tool to pull tables as rows, JSON or Excel; take a document out and see what
  falls; MCP server for Claude, Cursor or any MCP client.
- Pipeline: PDF parsing with OCR, layout, clause-aware chunking, local embeddings, rule-based statements, DeBERTa NLI
  screening plus a learned pair scorer, LLM screen and judge with structured output, code-side verification.
- Stack: FastAPI, PostgreSQL 16 with pgvector, React 18 + Vite + TypeScript (no React 19), hash routes, served under
  /oddclause. Strict CSP: no third-party scripts except the Cloudflare analytics beacon, no external fonts or CDNs.
- The model provider is configurable; the UI shows the model in use from /api/info.

## Brand Commitments
- Name: OddClause (confirmed fixed). Everything else about the look, including logo mark, palette and copy wording, may be
  replaced.
- Voice (existing, keep): plain, specific, no hype, no em or en dashes, no AI-sounding prose. Not legal advice; the footer
  says so.

## Evidence on Hand
- Live sample sets with real findings and page images (served by the API).
- Measured results, served by /api/evals and shown on #/accuracy: retrieval recall@8 on 388 LegalBench-RAG questions
  (69.4% baseline to 88.8%); conflict detection on 16 held-out CUAD contracts with CLAUSE edits (45 of 47 found, 0 of 48
  traps flagged, about 24k LLM tokens per set, Dec 18 run); red-team results.
- No testimonials, customer logos, pricing or user counts exist. Do not invent any.

## Product Principles
1. Show the evidence on the page, not a summary of it.
2. Never claim more than was measured; publish the misses.
3. Use the model only where judgement is needed, and check what it says.
4. No account and no friction before the first result.

## Accessibility & Inclusion
WCAG 2.2 AA contrast in light and dark themes, full keyboard use, visible focus, prefers-reduced-motion respected for all
animation, usable down to 375px wide.
