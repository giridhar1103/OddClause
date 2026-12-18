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

## Why the LLM no longer reads every statement

The first version asked the model to extract claims and then judged up to 240 pairs. On an 18 page file that was about
180,000 tokens, more than twenty times the text itself. Rules now take statements out, a small local NLI model flags
likely clashes, and the LLM sees one compact sheet and a handful of groups. Asking it to line statements up by matter
first, instead of asking for conflicts directly, raised the practice score from 31 to 36 of 39 and shortened its replies.

## Measuring on real contracts, and what that changed

The hand-written folders were too tidy to show the faults that matter. `evals/realsets.py` plants conflicts into real
CUAD contracts the way CLASH (2026) builds its test sets, using edits from CLAUSE (EACL 2026) that people had checked: one
inside the contract, the rest in a second document reworded by a model, plus three correct restatements as traps. Two
models from different vendors checked every planted edit and every rewording, and only items both kept are scored
(agreement 93%, Cohen's kappa 0.55 on the edits). Unplanned findings are judged by the other vendor's model, so the app is
never graded by the model that runs it.

**A duplicate filter was throwing away confirmed conflicts.** Findings counted as repeats when their titles shared two
words and their passages were within 160 characters. In a one page order form every sentence is that close to every
other, and "notice to Cano" read like "notice to Boyd". A finding is now a repeat only when it quotes the same passages,
or neighbouring ones when the titles also agree on every name and value.

**A better local model at the start helps, and single runs mislead.** A logistic regression over embeddings, the
inference model's scores and value comparisons separates real clashes from similar clauses far better than the inference
model alone (AUROC 0.92 against 0.70 on contracts it never saw). Its hints, with near copies as candidates and twin
clauses judged by code, raised the planted score on the test contracts from 85% to 96%. That run found only 1 real
problem beyond the planted ones, against 12 in the baseline run, which looked like the hints crowding out the screening
step. Running the old hints again on the same day found 3, and 6 fewer planted conflicts (McNemar p = 0.03). Most of the
gap was the day, not the change: the same pipeline finds a different set of unplanted problems from run to run. So
comparisons are now made on the same day, item by item, and real findings are judged by another vendor's model.

**Also tried and left off, each for a measured reason:** a shorter screening reply (18% fewer tokens, 4 of 18 conflicts
lost), a second screening pass in another order (two to four times the tokens, no gain), overlapping sheets (every planted
pair was already on one sheet), judging one group per call (twice the tokens, no gain), fine-tuning the inference model
(too slow on a shared four-core CPU), and telling the model to work out dates from periods (no gain on the red-team sets).

**Red team.** GPT wrote document sets designed to break the detector, without seeing its code or prompts: conflicts
behind units, dates, definitions, tables and aliases, traps that only look like conflicts, and a sentence telling an AI
reader to ignore conflicts (it had no effect). The clearest remaining weakness is date arithmetic: "75 days after 31
December" is 16 March, and the model does not reliably work that out. That belongs in code, like amounts already are.
