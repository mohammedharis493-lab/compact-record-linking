import unittest
from decimal import Decimal
from matching import Record, reconcile, approve_suggestion


def row(key, tax, name, amount="100", doc=""):
    return Record(key, tax, name, Decimal(amount), doc)


class MatchingTests(unittest.TestCase):
    def test_exact_records_are_consumed_once(self):
        b = [row("a", "T-001", "Example One", doc="INV-1"), row("b", "T-001", "Example Two", doc="INV-2")]
        s = [row("x", "T-001", "Example One", doc="INV-1"), row("y", "T-001", "Example Two", doc="INV-2")]
        r = reconcile(b, s)
        self.assertEqual({(m.left_key, m.right_key) for m in r.matches}, {("a", "x"), ("b", "y")})
        self.assertFalse(r.suggestions)
        self.assertEqual(len({m.right_key for m in r.matches}), len(r.matches))

    def test_name_stage_resolves_distinct_parties(self):
        b = [row("a", "", "Alpha Supplies")]
        s = [row("x", "", "Alpha Supplies")]
        self.assertEqual(reconcile(b, s).matches[0].stage, "EXACT_PARTY")

    def test_ambiguous_records_are_not_auto_matched(self):
        b = [row("a", "GST-1", "A"), row("b", "GST-1", "B")]
        s = [row("x", "GST-1", "C")]
        r = reconcile(b, s)
        self.assertFalse(r.matches)
        self.assertEqual(r.remaining_right, ("x",))

    def test_conflicting_invoice_refs_cannot_auto_match(self):
        r = reconcile([row("a", "ID-1", "A", doc="1")], [row("x", "ID-1", "A", doc="2")])
        self.assertFalse(r.matches)

    def test_fuzzy_requires_explicit_approval_and_reserves_once(self):
        r = reconcile([row("a", "", "Greenfield Traders")], [row("x", "", "Green Field Trader")])
        self.assertFalse(r.matches)
        self.assertEqual(len(r.suggestions), 1)
        updated = approve_suggestion(r, r.suggestions[0])
        self.assertEqual(updated.matches[0].stage, "MANUAL_APPROVAL")
        self.assertFalse(updated.remaining_right)
        with self.assertRaises(ValueError):
            approve_suggestion(updated, r.suggestions[0])

    def test_decimal_validation_and_tolerance(self):
        b = [row("a", "ID-1", "A", "100.00")]
        s = [row("x", "ID-1", "A", "100.01")]
        self.assertFalse(reconcile(b, s).matches)
        self.assertEqual(len(reconcile(b, s, tolerance=Decimal("0.01")).matches), 1)

    def test_duplicate_keys_rejected(self):
        with self.assertRaises(ValueError):
            reconcile([row("a", "X", "A"), row("a", "Y", "B")], [])


if __name__ == "__main__":
    unittest.main()
