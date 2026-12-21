"""Free-tier cache / static export tests (synthetic data only)."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from career_intelligence.engine import Config, build_report  # noqa: E402
from career_intelligence.free_tier import (  # noqa: E402
    ReportCache, cached_report, export_static, sample_deadlines,
    source_fingerprint,
)


class FreeTierTests(unittest.TestCase):
    def test_fingerprint_changes_with_source(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "tracker.md"
            src.write_text("one", encoding="utf-8")
            first = source_fingerprint([src])
            self.assertEqual(first, source_fingerprint([src]))
            src.write_text("one two three", encoding="utf-8")
            self.assertNotEqual(first, source_fingerprint([src]))
            self.assertNotEqual(first, source_fingerprint([Path(td) / "gone"]))

    def test_report_cache_hit_miss_and_corruption(self):
        with tempfile.TemporaryDirectory() as td:
            cache = ReportCache(Path(td) / "cache.json")
            self.assertIsNone(cache.get("fp"))
            cache.put("fp", {"applications": {"today": 1}})
            self.assertEqual(cache.get("fp")["applications"]["today"], 1)
            self.assertIsNone(cache.get("other-fp"))
            (Path(td) / "cache.json").write_text("junk", encoding="utf-8")
            self.assertIsNone(cache.get("fp"))  # corrupt = miss, not crash
            self.assertEqual(cache.stats()["hits"], 1)
            cache.clear()
            self.assertIsNone(cache.get("fp"))

    def test_cached_report_rebuilds_only_on_change(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src.md"
            src.write_text("v1", encoding="utf-8")
            cache = ReportCache(Path(td) / "cache.json")
            builds = []

            def builder():
                builds.append(1)
                return {"build": len(builds)}

            report, from_cache = cached_report(cache, [src], builder)
            self.assertEqual((report["build"], from_cache), (1, False))
            report, from_cache = cached_report(cache, [src], builder)
            self.assertEqual((report["build"], from_cache), (1, True))
            src.write_text("v2 longer", encoding="utf-8")
            report, from_cache = cached_report(cache, [src], builder)
            self.assertEqual((report["build"], from_cache), (2, False))

    def test_static_export_is_self_contained_html(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Config(workspace=Path(td))
            report = build_report(cfg, date(2026, 12, 21))
            out = export_static(report, Path(td) / "site" / "index.html")
            html = out.read_text(encoding="utf-8")
            self.assertIn("Career Intelligence", html)
            self.assertNotIn("http://", html)
            self.assertNotIn("https://", html)

    def test_sample_deadlines_are_copies(self):
        first = sample_deadlines()
        first[0]["title"] = "mutated"
        self.assertNotEqual(sample_deadlines()[0]["title"], "mutated")


if __name__ == "__main__":
    unittest.main()
