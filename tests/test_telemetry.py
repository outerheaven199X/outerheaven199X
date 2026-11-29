from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


telemetry = load_module('telemetry', 'update_telemetry.py')
publisher = load_module('publisher', 'publish_activity_totals.py')


def snapshot(commits=20, prs=10):
    return dict(schema_version=1, total_commits=commits, total_pull_requests=prs,
                includes_private_activity=True, updated_at='2026-01-03T12:00:00+00:00',
                source='Authenticated GitHub Search API; owner-attributed activity across accessible repositories')


def fixture(days, end='2026-01-03'):
    return dict(days=[dict(date=d, count=c) for d, c in days], coverage_end=end,
                coverage_start=days[0][0], updated_at='2026-01-03T13:00:00+00:00', activity_totals=snapshot())


class TelemetryTests(unittest.TestCase):
    def test_year_boundary_and_unfinished_today(self):
        data = fixture([('2025-12-30', 4), ('2025-12-31', 1), ('2026-01-01', 2),
                        ('2026-01-02', 3), ('2026-01-03', 0)])
        self.assertEqual(telemetry.metrics(data), (10, 5, 4, 4))

    def test_completed_empty_day_breaks_streak(self):
        self.assertEqual(telemetry.metrics(fixture([('2026-01-01', 8), ('2026-01-02', 0), ('2026-01-03', 0)])), (8, 8, 0, 1))

    def test_render_preserves_counters_and_their_own_timestamp(self):
        data = fixture([('2026-01-03', 8)])
        for mobile in (False, True):
            svg = telemetry.render(data, mobile=mobile)
            self.assertIn('TOTAL COMMITS', svg)
            self.assertIn('PULL REQUESTS', svg)
            self.assertIn('COMMITS + PRS: 2026-01-03 12:00 UTC', svg)
            self.assertIn('CALENDAR: 2026-01-03 13:00 UTC', svg)
            for node in ET.fromstring(svg).iter():
                self.assertNotIn(node.tag.split('}')[-1], ('script', 'foreignObject', 'image'))

    def test_public_workflow_keeps_authenticated_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'data').mkdir()
            (root / 'data/activity-totals.json').write_text(json.dumps(snapshot()), encoding='utf-8')
            with patch.object(telemetry, 'ROOT', root), patch.dict(os.environ, {}, clear=True):
                self.assertEqual(telemetry.activity_totals(), snapshot())
                with patch.dict(os.environ, {'ACTIVITY_TOTAL_COMMITS': '21'}):
                    with self.assertRaises(ValueError):
                        telemetry.activity_totals()
                with patch.dict(os.environ, {'ACTIVITY_TOTAL_COMMITS': '19', 'ACTIVITY_TOTAL_PRS': '10',
                                              'ACTIVITY_UPDATED_AT': datetime.now(timezone.utc).isoformat()}):
                    with self.assertRaises(ValueError):
                        telemetry.activity_totals()

    def test_publisher_only_returns_combined_totals(self):
        with patch.object(publisher, 'gh_json', return_value={'login': publisher.LOGIN}), \
             patch.object(publisher, 'search_count', side_effect=[20, 10, 15, 8]):
            result = publisher.collect()
            self.assertEqual(result['total_commits'], 20)
            self.assertEqual(result['total_pull_requests'], 10)
            self.assertEqual(set(result), set(snapshot()))

    def test_missing_private_access_and_incomplete_search_fail(self):
        with patch.object(publisher, 'gh_json', return_value={'login': publisher.LOGIN}), \
             patch.object(publisher, 'search_count', side_effect=[20, 10, 0, 0]):
            with self.assertRaises(RuntimeError):
                publisher.collect()
        with patch.object(publisher, 'gh_json', return_value={'count': 20, 'incomplete': True}):
            with self.assertRaises(RuntimeError):
                publisher.search_count('commits', 'author:example')

    def test_counter_regression_is_not_published(self):
        with self.assertRaises(RuntimeError):
            publisher.reject_regression(snapshot(commits=5), snapshot())


if __name__ == '__main__':
    unittest.main()
