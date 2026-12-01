"""Checks for the proposed site rules (config/site_rules_draft.json).

The draft keeps site_verified=false, so the live app ignores its rules. These
tests evaluate what the rules WOULD do once approved, using the same Item
construction as waste_sorter/__main__.py.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from prepare_small_portions import GROUPS  # noqa: E402
from waste_sorter.decision import VALID, Item, assess  # noqa: E402

CONFIG = json.loads((ROOT / 'config' / 'site_rules_draft.json').read_text(encoding='utf-8'))
INTENTIONAL_FALLBACK = {'cup'}  # mixed materials: no rule, uncertainty fallback


def items(*labels, confidence=0.95, approved=True):
    rules = CONFIG['rules'] if approved else {}
    return [Item(label, confidence, rules.get(label), label in CONFIG['unsupported_labels'])
            for label in labels]


def decide(*labels, **kwargs):
    return assess(items(*labels, **kwargs), complete=True, empty=False,
                  threshold=CONFIG['classification_threshold'])


def outcome(*labels, **kwargs):
    d = decide(*labels, **kwargs)
    return d.status, d.category


class RulesDraftTest(unittest.TestCase):
    def test_draft_is_not_active(self):
        self.assertFalse(CONFIG['site_verified'])

    def test_rule_values_are_commands(self):
        self.assertTrue(set(CONFIG['rules'].values()) <= VALID)

    def test_every_model_class_has_a_decision(self):
        for label in GROUPS:
            in_rules = label in CONFIG['rules']
            unsupported = label in CONFIG['unsupported_labels']
            self.assertFalse(in_rules and unsupported, label)
            self.assertTrue(in_rules or unsupported or label in INTENTIONAL_FALLBACK, label)

    def test_same_destination_batch_is_ready(self):
        self.assertEqual(outcome('metal_can', 'plastic_container'), ('READY', 'recycling'))
        self.assertEqual(outcome('paper', 'cardboard'), ('READY', 'paper'))

    def test_mixed_destinations_are_blocked(self):
        self.assertEqual(decide('metal_can', 'paper').status, 'ERROR_MIXED_WASTE')

    def test_cup_uses_uncertainty_fallback_not_mixed(self):
        self.assertEqual(outcome('cup'), ('UNSURE', 'general'))
        self.assertEqual(outcome('paper', 'cup'), ('UNSURE', 'general'))

    def test_separate_streams_get_no_command(self):
        for label in ('plastic_bottle', 'glass_bottle', 'needs_review'):
            self.assertEqual(decide(label).status, 'ERROR_UNSUPPORTED', label)

    def test_planned_cup_split(self):
        self.assertEqual(outcome('paper_cup', 'paper'), ('READY', 'paper'))
        self.assertEqual(outcome('plastic_cup', 'metal_can'), ('READY', 'recycling'))
        self.assertEqual(decide('paper_cup', 'plastic_cup').status, 'ERROR_MIXED_WASTE')

    def test_low_confidence_is_unsure(self):
        self.assertEqual(outcome('metal_can', confidence=0.5), ('UNSURE', 'general'))

    def test_unapproved_rules_only_fall_back(self):
        self.assertEqual(outcome('metal_can', approved=False), ('UNSURE', 'general'))


if __name__ == '__main__':
    unittest.main()
