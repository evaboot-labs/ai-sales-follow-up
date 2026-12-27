"""python3 -m unittest test_candidates"""
import unittest
from unittest import mock

import follow_up


class Candidates(unittest.TestCase):
    def test_only_contacts_with_an_email_are_searched(self):
        # Instantly refuses a lead without an email, and that error would stop the run for everyone after it.
        with mock.patch.object(follow_up, "hubspot", return_value={"results": []}) as hubspot:
            follow_up.candidates()
        filters = hubspot.call_args.args[2]["filterGroups"][0]["filters"]
        self.assertIn({"propertyName": "email", "operator": "HAS_PROPERTY"}, filters)
        self.assertEqual(len(filters), 3)


if __name__ == "__main__":
    unittest.main()
