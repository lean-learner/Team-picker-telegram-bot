from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.validate_matches import validate_matches


class ValidateMatchesTests(unittest.TestCase):
    def test_matches_wrapper_is_accepted(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "matches.json"
            path.write_text(
                """
                {
                  "matches": [
                    {
                      "id": "m1",
                      "n": 1,
                      "stage": "Group",
                      "date": "2026-06-13T00:00:00Z",
                      "status": "scheduled",
                      "home": {"code": "USA"},
                      "away": {"code": "PAR"}
                    }
                  ]
                }
                """,
                encoding="utf-8",
            )

            errors = validate_matches(path)

        self.assertEqual(errors, [])

    def test_duplicate_ids_are_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "matches.json"
            path.write_text(
                """
                [
                  {
                    "id": "m1",
                    "n": 1,
                    "stage": "Group",
                    "date": "2026-06-13T00:00:00Z",
                    "status": "scheduled",
                    "home": {"code": "USA"},
                    "away": {"code": "PAR"}
                  },
                  {
                    "id": "m1",
                    "n": 2,
                    "stage": "Group",
                    "date": "2026-06-14T00:00:00Z",
                    "status": "scheduled",
                    "home": {"code": "MEX"},
                    "away": {"code": "CAN"}
                  }
                ]
                """,
                encoding="utf-8",
            )

            errors = validate_matches(path)

        self.assertTrue(any("duplicate id" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
