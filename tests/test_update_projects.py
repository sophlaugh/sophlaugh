"""Offline regression tests for the public profile feed."""
import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("update_projects", ROOT / "scripts/update_projects.py")
feed = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(feed)

def repo(name, **overrides):
    return {"name": name, "html_url": f"https://github.com/sophlaugh/{name}",
            "description": "Sample project", "private": False, "fork": False,
            "archived": False, **overrides}

class FeedTests(unittest.TestCase):
    def test_real_readme_has_ordered_markers(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(text.count(feed.START), 1)
        self.assertEqual(text.count(feed.END), 1)
        self.assertLess(text.index(feed.START), text.index(feed.END))

    def test_public_filter_excludes_private_fork_archived_and_excluded(self):
        data = [repo("visible"), repo("hidden", private=True), repo("forked", fork=True),
                repo("archived", archived=True), repo("sophlaugh"), repo("rea")]
        with patch.object(feed, "urlopen", return_value=io.StringIO(json.dumps(data))):
            self.assertEqual([r["name"] for r in feed.get_public_repos()], ["visible"])

    def test_only_marked_content_changes_and_is_idempotent(self):
        prefix = "# My profile\nCurated material.\n"
        suffix = "\n## Research\nKeep this unchanged.\n"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "README.md"
            path.write_text(prefix + feed.START + "\nOld\n" + feed.END + suffix, encoding="utf-8")
            with patch.object(feed, "README", path), patch.object(feed, "get_public_repos", return_value=[repo("visible")]):
                feed.main()
                first = path.read_text(encoding="utf-8")
                self.assertTrue(first.startswith(prefix + feed.START))
                self.assertTrue(first.endswith(feed.END + suffix))
                self.assertIn("**[visible]", first)
                self.assertNotIn("Old", first)
                feed.main()
                self.assertEqual(path.read_text(encoding="utf-8"), first)

    def test_missing_duplicate_or_reversed_markers_fail_closed(self):
        for text in [feed.START, feed.END + feed.START, feed.START * 2 + feed.END]:
            with self.subTest(text=text), TemporaryDirectory() as tmp:
                path = Path(tmp) / "README.md"
                path.write_text(text, encoding="utf-8")
                with patch.object(feed, "README", path), patch.object(feed, "get_public_repos") as get:
                    with self.assertRaises(ValueError):
                        feed.main()
                    get.assert_not_called()
                    self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_empty_result_remains_valid(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "README.md"
            path.write_text(feed.START + "\nOld\n" + feed.END, encoding="utf-8")
            with patch.object(feed, "README", path), patch.object(feed, "get_public_repos", return_value=[]):
                feed.main()
                self.assertIn("No public projects to display.", path.read_text(encoding="utf-8"))

    def test_limit_eight_projects(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "README.md"
            path.write_text(feed.START + "\nOld\n" + feed.END, encoding="utf-8")
            with patch.object(feed, "README", path), patch.object(feed, "get_public_repos", return_value=[repo(f"project{i}") for i in range(10)]):
                feed.main()
                text = path.read_text(encoding="utf-8")
                self.assertIn("project7", text)
                self.assertNotIn("project8", text)

if __name__ == "__main__":
    unittest.main()
