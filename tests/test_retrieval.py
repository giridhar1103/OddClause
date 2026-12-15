import numpy as np

from clauselight.retrieval import BM25, rrf, tokens, top
from evals.legalbench import score


def test_stemming_joins_word_forms():
    assert len({*tokens("terminate terminated terminating termination")}) == 1


def test_bm25_prefers_the_rarer_match():
    ix = BM25(["the company shall pay fees", "insurance must be carried by the company",
               "the company shall pay taxes"])
    assert top(ix.scores("who carries insurance for the company"), 1) == [1]
    assert top(ix.scores("zebra"), 3, positive=True) == []


def test_bm25_on_an_empty_contract():
    assert BM25([]).scores("anything").shape == (0,)


def test_rank_fusion_rewards_agreement():
    assert rrf([[1, 2, 3], [2, 4, 1]])[0] == 2


def test_top_is_stable():
    assert top(np.array([1.0, 1.0, 2.0]), 3) == [2, 0, 1]


def test_benchmark_score_counts_characters():
    recall, precision = score([("a", 0, 100)], [("a", 50, 150), ("b", 0, 100)])
    assert (recall, precision) == (0.5, 0.25)
