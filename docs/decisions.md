# Decisions

Short notes on choices that were not obvious, with the measurement behind each.

**Clauses, not fixed sizes.** Splitting at the contract's own numbering found more of the marked text
than any change to search. See the accuracy page for every combination.

**The reranker is blended, not trusted.** Ordering by the cross-encoder alone lowered recall on
contracts. Averaging its order with the first-stage order was level or slightly better, so that is
what runs.

**The reranker's scoring head is applied by hand.** The published ONNX file for the Ettin reranker
stops at the encoder. Using its raw output as a score looks plausible and ranks badly. The dense,
norm and output layers are loaded from the same repository and applied in NumPy.

**An adapter instead of a full fine-tune.** Training one 384 x 384 matrix on question vectors takes
minutes on a CPU, leaves stored vectors alone, and can be removed by deleting a file. It was tested
on unseen contracts, unseen question types and a second dataset before being used.

**"Not in this contract" needs a second search.** It is the most damaging answer to get wrong. The
first version missed a confidentiality clause because the right passage ranked sixth.

**Quotes are matched exactly.** Only white space, hyphenation, case and quote style may differ.
Fuzzy matching would accept a changed number.

**No vision models or graph index.** Document vision models need a GPU to be usable, and contracts
in the test set had a clean text layer and their own structure.

**PostgreSQL for everything.** One contract has a few hundred passages at most, so pgvector scans
them exactly. There is no index to tune and deleting a contract removes every trace in one statement.

**Quotes instead of boxes.** Published tests of vision models put their evidence boxes far from where
people would draw them, while asking for quotes and locating them afterwards found several times more. So
the model quotes, and the position comes from the parser.

**Two readers with opposite instructions.** The first keeps anything doubtful, because a discarded pair is
gone. The second gets the surrounding clauses and is told to prove the conflict wrong. Work on policy
documents (CLASH, 2026) found that this context is what removes false alarms, and that the commonest one
is a general rule set against its own exception.

**A settled conflict is still a finding.** An early version threw away conflicts that a precedence clause
resolves. But the person holding the losing document is the one who needs to know, so they are kept and
the prevailing document is named.

**Groups need every member to be alike.** Joining pairs that share a claim worked on short samples. On a
real distributor agreement it chained seventeen loosely related clauses into one group, which was then
rejected as a whole, hiding a real change.

**Selection is drawn from stored word positions, not a browser text layer.** Selected text, citations and
highlights share one set of coordinates, so they can't drift apart, and scanned pages behave the same.

**PDFium is behind a lock.** It is not safe to enter from two threads. A browser asking for several pages
at once could hang the server. Rendered pages are kept on disk, so the lock is rarely waited on.

**Retries are for outages.** A failed model call is tried again later. A bug is not, because it would fail
the same way and pay for the model each time.

## Statement extraction without an LLM

- **Context.** The first version used the LLM to extract claims and to judge up to 240 pairs per set: about 180,000
  tokens for an 18-page document.
- **Decision.** Rule-based statement extraction; a local NLI cross-encoder flags likely clashes; the LLM screens one
  numbered sheet per set and judges the resulting groups against the source text.
- **Evidence.** 23,600 tokens on the same document, cached input included. Asking the screening step to group statements
  by subject before marking clashes raised development recall from 31/39 to 36/39.

## Duplicate filter

- **Context.** On the real-contract benchmark, conflicts confirmed by the judge were missing from the output.
- **Cause.** Findings were treated as repeats when their titles shared two words and their passages were within 160
  characters. In a one-page companion document all sentences are that close.
- **Decision.** A repeat must cite the same passages; neighbouring passages count only when the titles also share every
  name and value.

## Learned pair scorer for screening hints

- **Decision.** Logistic regression over sentence embeddings, NLI scores in both directions, value comparison and
  negation or modality flips, trained on CLAUSE and ContractNLI pairs from contracts disjoint from the test split.
- **Evidence.** Held-out pairs: AUROC 0.89 against 0.72 for the NLI model alone. Test split, same day, paired: 45/47
  against 39/47 (McNemar p = 0.031).
- **Caveat.** Its training pairs come from the same edit process as the planted conflicts.

## Evaluation practice

- Benchmarks use held-out contracts; all development uses separate practice splits.
- Answer keys are checked by two LLMs from different vendors; only agreed items are scored.
- Configurations are compared on the same day, paired by item, with an exact McNemar test. Findings beyond the planted
  conflicts vary between runs of one configuration (12 and 3 genuine extras in two runs of near-identical code), so they
  are judged by the second vendor's model and reported, not used for comparison.

## Rejected after measurement

| Variant | Result | Reason |
|---|---|---|
| Screening returns only clashing groups | 14/17 vs 17/17, -18% tokens | Recall loss |
| Second screening pass, reordered | 19/22 vs 18/22, +158% tokens | Cost |
| One group per judge call | no change on 3 sets, +128% tokens | Cost |
| Overlapping sheets | 15/22 vs 18/22 | No gain; all planted pairs were already on one sheet |
| Prompted date arithmetic | no gain on adversarial practice sets | No gain |
| Fine-tuned DeBERTa-v3 cross-encoder | not finished | About 12 s per step on the shared CPU |

## Known gap

Implied arithmetic ("75 days after 31 December", a percentage of an amended fee) is left to the LLM and is missed in
the adversarial sets. It should be computed in code, as explicit amounts and periods already are.
