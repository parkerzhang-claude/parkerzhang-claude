"""Run: python3 .github/scripts/test_votes.py"""

import unittest
import xml.dom.minidom

import votes


def issue(number, title, user=1, kind="User", **extra):
    return {"number": number, "title": title, "user": {"id": user, "type": kind}, "state": "open", **extra}


class TallyTests(unittest.TestCase):
    def test_counts_valid_votes(self):
        self.assertEqual(votes.tally([issue(1, "vote: A", 1), issue(2, "vote:C", 2)]),
                         {"A": 1, "B": 0, "C": 1, "D": 0})

    def test_newest_vote_per_account_wins(self):
        self.assertEqual(votes.tally([issue(2, "vote: B"), issue(1, "vote: A")])["B"], 1)
        self.assertEqual(votes.tally([issue(2, "vote: B"), issue(1, "vote: A")])["A"], 0)

    def test_other_titles_ignored(self):
        bad = ["vote: E", "vote: A; rm -rf /", "$(id)", "bug report", "vote: <script>", "", None]
        self.assertEqual(sum(votes.tally([issue(i, t, i) for i, t in enumerate(bad)]).values()), 0)

    def test_bots_prs_and_void_ignored(self):
        items = [issue(1, "vote: A", 1, "Bot"), issue(2, "vote: A", 2, pull_request={}),
                 issue(3, "vote: A", 3, state_reason="not_planned")]
        self.assertEqual(votes.tally(items)["A"], 0)


class RenderTests(unittest.TestCase):
    def test_valid_xml_with_and_without_votes(self):
        for lang in votes.TEXT:
            for counts in ({"A": 0, "B": 0, "C": 0, "D": 0}, {"A": 1, "B": 5, "C": 9, "D": 0}):
                xml.dom.minidom.parseString(votes.render(counts, lang))


if __name__ == "__main__":
    unittest.main()
