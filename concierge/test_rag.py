"""Offline checks using synthetic records and no API calls."""
import unittest
from unittest.mock import patch
from concierge import rag


class RetrievalTests(unittest.TestCase):
    def test_empty_search_skips_model(self):
        with patch.object(rag, "get_evidence", return_value=[]), patch.object(rag, "generate_answer") as model:
            self.assertEqual(rag.answer_question("Noise?")["evidence"], [])
            model.assert_not_called()

    def test_price_limit_is_exclusive(self):
        self.assertFalse(rag.matches_filters("GUEST REVIEW", {"price": 150}, max_price=150))

    def test_groups_by_warehouse_host_status(self):
        rows = [("1", "Helpful", {"host_id": "10"}), ("2", "Quick", {"host_id": "20"})]
        with patch.object(rag, "load_collections", return_value=(None, None)), \
             patch.object(rag, "load_superhosts", return_value={"10": "t", "20": "f"}), \
             patch.object(rag, "search", return_value=rows):
            groups = rag.search_superhost_groups("Check-in?", [], None)
        self.assertEqual(groups, {"SUPERHOSTS": rows[:1], "OTHER HOSTS": rows[1:]})
