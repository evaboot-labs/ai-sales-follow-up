"""Tests for the Instantly reply sync. Instantly and HubSpot are replaced with fakes: no key, no network.

    python3 -m unittest -v test_follow_up
"""
import contextlib
import io
import unittest
from unittest import mock

import follow_up


def leads(start, count, replied=()):
    return [{"id": f"lead-{i}", "email": f"lead{i}@example.com", "email_reply_count": 1 if i in replied else 0}
            for i in range(start, start + count)]


class FakeInstantly:
    """Serves the pages in order, keyed by the cursor of the page before."""

    def __init__(self, pages):
        self.pages, self.bodies = pages, []

    def __call__(self, method, path, body=None):
        assert (method, path) == ("POST", "/leads/list"), (method, path)
        self.bodies.append(body)
        return self.pages[body.get("starting_after")]


def fake_hubspot(method, path, body=None):
    """Every email is one HubSpot contact that has not replied yet."""
    email = body["filterGroups"][0]["filters"][0]["value"]
    return {"results": [{"id": "c-" + email, "properties": {"ai_followup_status": "active"}}]}


class SyncReplies(unittest.TestCase):
    def run_sync(self, instantly):
        out = io.StringIO()
        with mock.patch.object(follow_up, "call", side_effect=AssertionError("network call")), \
                mock.patch.object(follow_up, "CAMPAIGN", "camp-1"), \
                mock.patch.object(follow_up, "instantly", instantly), \
                mock.patch.object(follow_up, "hubspot", side_effect=fake_hubspot), \
                mock.patch.object(follow_up, "update") as update, contextlib.redirect_stdout(out):
            replied = follow_up.sync_replies()
        return replied, update, out.getvalue()

    def test_reply_on_the_last_of_three_pages_is_copied(self):
        instantly = FakeInstantly({
            None: {"items": leads(0, 100), "next_starting_after": "lead-99"},
            "lead-99": {"items": leads(100, 100), "next_starting_after": "lead-199"},
            "lead-199": {"items": leads(200, 50, replied={249})},
        })
        replied, update, _ = self.run_sync(instantly)
        self.assertEqual(replied, ["lead249@example.com"])
        update.assert_called_once_with("c-lead249@example.com", {"ai_followup_status": "replied"})
        self.assertEqual([b.get("starting_after") for b in instantly.bodies], [None, "lead-99", "lead-199"])
        self.assertTrue(all(b["campaign"] == "camp-1" and b["limit"] == 100 for b in instantly.bodies))

    def test_one_page_asks_once(self):
        instantly = FakeInstantly({None: {"items": leads(0, 3, replied={1}), "next_starting_after": None}})
        replied, update, _ = self.run_sync(instantly)
        self.assertEqual(replied, ["lead1@example.com"])
        self.assertEqual(len(instantly.bodies), 1)
        self.assertNotIn("starting_after", instantly.bodies[0])
        update.assert_called_once()

    def test_a_cursor_that_never_ends_stops_at_the_cap(self):
        never_ends = mock.Mock(return_value={"items": leads(0, 1), "next_starting_after": "lead-0"})
        with mock.patch.object(follow_up, "LEAD_PAGES", 5):
            replied, update, out = self.run_sync(never_ends)
        self.assertEqual(never_ends.call_count, 5)
        self.assertEqual(replied, [])
        update.assert_not_called()
        self.assertIn("read 5 pages of Instantly leads and stopped", out)

    def test_empty_campaign_does_nothing(self):
        instantly = FakeInstantly({None: {"items": []}})
        replied, update, out = self.run_sync(instantly)
        self.assertEqual(replied, [])
        self.assertEqual(len(instantly.bodies), 1)
        update.assert_not_called()
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
