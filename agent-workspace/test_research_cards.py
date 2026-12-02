"""Offline checks: python3 -m unittest discover -s agent-workspace -p 'test_*.py'."""
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('research_helpers', Path(__file__).with_name('agent_helpers.py'))
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)


class ResearchCardsTests(unittest.TestCase):
    def test_partial_failures_selection_and_truncation(self):
        tabs = [dict(targetId=t, url='https://example.com/' + t, owner=None)
                for t in ('good', 'closed', 'ignored')]
        browser = types.SimpleNamespace(
            list_tabs=lambda **kw: tabs,
            switch_tab=lambda tab: None,
            js=lambda code: {'title': 'Source', 'url': 'https://example.com/good',
                             'text': 'Evidence', 'truncated': True})
        def switch(tab):
            if tab['targetId'] == 'closed':
                raise RuntimeError('tab-closed')
        browser.switch_tab = switch
        with patch.dict(sys.modules, {'browser_harness': types.SimpleNamespace(helpers=browser)}):
            result = helpers.collect_research_tabs(['good', 'closed', 'missing'])
        self.assertEqual(len(result['pages']), 1)
        self.assertTrue(result['pages'][0]['truncated'])
        self.assertEqual(len(result['errors']), 2)

    def test_export_unicode_provenance_and_no_overwrite(self):
        card = dict(title='网页标题', url='https://example.com/a', points=['事实一', '事实二'],
                    angle='创作建议', truncated=True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cards.md'
            helpers.export_research_cards([card], path, [{'error': 'tab-closed'}])
            text = path.read_text()
            for expected in ('网页标题', 'https://example.com/a', '事实一', '创作建议', '未覆盖全文', 'tab-closed'):
                self.assertIn(expected, text)
            with self.assertRaises(FileExistsError):
                helpers.export_research_cards([card], path)
            self.assertEqual(text, path.read_text())

    def test_invalid_card_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cards.md'
            with self.assertRaises(ValueError):
                helpers.export_research_cards([dict(title='bad', url='javascript:alert(1)', points=['x'], angle='x')], path)
            self.assertFalse(path.exists())


if __name__ == '__main__':
    unittest.main()
