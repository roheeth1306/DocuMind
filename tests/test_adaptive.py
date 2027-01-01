"""Routing tests with real Qdrant and deterministic model doubles."""
import unittest
from unittest.mock import patch

import numpy as np

import vector_store as store


class AdaptiveTests(unittest.TestCase):
    def test_thresholds(self):
        self.assertFalse(store.needs_reranking(0.75, 0.45))
        self.assertTrue(store.needs_reranking(0.74, 0.99))
        self.assertTrue(store.needs_reranking(1, 0.44))

    def setUp(self):
        self.chunks = [dict(text=text, source=source, page=i+1)
                       for i, (text, source) in enumerate([
                           ("alpha", "a"), ("beta", "a"), ("alpha", "b")])]
        self.index = store.HybridIndex(self.chunks, np.eye(3, dtype="float32"))
        self.addCleanup(self.index.client.close)
        for name in ("embed_texts", "get_reranker"):
            mock = patch.object(store, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.embed_texts.return_value = self.index.vectors[:1]
        self.get_reranker.return_value.predict.return_value = [-1, 1]

    def query(self, question, **kwargs):
        return store.search(self.index, self.chunks, question, source="a", **kwargs)

    def test_agreement_skips_and_preserves_hybrid(self):
        trace = {}
        results = self.query("alpha", trace=trace)
        self.assertFalse(trace["reranked"])
        self.assertEqual(results, self.query("alpha", mode="never"))
        self.assertEqual([r["page"] for r in results], [1, 2])
        self.get_reranker.assert_not_called()

    def test_dense_only_and_forced(self):
        for q, mode in [("unknown", "adaptive"), ("alpha", "always")]:
            trace = {}
            results = self.query(q, mode=mode, trace=trace)
            self.assertTrue(trace["reranked"])
            self.assertEqual([r["page"] for r in results], [2, 1])
            self.assertEqual(results[0]["rerank_score"], 1)
        self.assertEqual(self.query(" "), [])
        self.assertEqual(store.search(self.index, self.chunks, "alpha", source="missing"), [])
        with self.assertRaises(ValueError):
            self.query("alpha", mode="typo")
