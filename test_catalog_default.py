"""Tests for the empty-catalog default (T6, plan section 1.9).

Acceptance shape: with no explicit choice the world gets the empty
catalog; the reviewed 5-mechanism catalog (mechanism_catalog_v1.json)
is loaded only when chosen explicitly via --mechanisms.  The catalog
choice is registered as an experiment condition in the assumptions
ledger (entry #29, registered by T1).
"""
import json
import unittest
from pathlib import Path

import emergence

BASE = Path(__file__).resolve().parent
V1_IDS = ['rest_request_norm', 'rest_practice', 'nonmonetary_teaching_norm',
          'small_bridge_loan', 'verification_norm']


class CatalogDefault(unittest.TestCase):
    def test_default_is_empty_catalog(self):
        catalog = emergence.catalog_for(None, BASE)
        self.assertEqual(catalog, {'version': 1, 'mechanisms': []})

    def test_explicit_v1_loads_five_mechanisms(self):
        catalog = emergence.catalog_for('mechanism_catalog_v1.json', BASE)
        self.assertEqual([m['id'] for m in catalog['mechanisms']], V1_IDS)

    def test_configure_without_catalog_stays_empty(self):
        w = {'adaptive_version': 1}
        emergence.configure(w)
        self.assertEqual(w['mechanism_catalog']['mechanisms'], [])

    def test_catalog_choice_is_registered_in_ledger(self):
        ledger = json.loads((BASE / 'docs' / 'assumptions_ledger.json')
                            .read_text(encoding='utf-8'))
        entry = [e for e in ledger['entries'] if e['id'] == 29]
        self.assertEqual(len(entry), 1)
        self.assertIn('カタログ', entry[0]['statement'])


if __name__ == '__main__':
    unittest.main()
