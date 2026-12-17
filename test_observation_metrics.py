import unittest
from copy import deepcopy

import observation_metrics as om


def material_quarter():
    def row(opening, production, demand, consumed, unmet, closing):
        return dict(opening=opening, production=production, demand=demand,
                    consumed=consumed, unmet=unmet, imports=0, exports=0,
                    loss=0, closing=closing)
    return dict(period=4, regions={
        'R1': dict(population=10, labor=5, commodities={
            'food': row(10, 100, 80, 70, 10, 35),
            'fuel': row(0, 30, 20, 20, 0, 10)}),
        'R2': dict(population=4, labor=2, commodities={
            'food': row(0, 25, 20, 20, 0, 5),
            'fuel': row(0, 5, 10, 5, 5, 0)}),
    })


def fixture():
    return {
        'period': 4, 'event_seq': 99, 'seed': 42, 'runner': 'test',
        'phase': 'ready', 'initial_source': 'fixture',
        'config': {'actors': 3}, 'assumptions': {'x': 1},
        'rng': {'state': [1, 2, 3]}, 'rng_streams': {'a': {}, 'b': {}},
        'actors': {
            'a': dict(type='person', alive=True, location='X', mood=0.5,
                      dissatisfaction=0, unmet=0, arrears=0, hours=10,
                      inventory={'O1': 2}, known_objects=[]),
            'b': dict(type='person', alive=True, location='X', mood=0.7,
                      dissatisfaction=1, unmet=2, arrears=5, hours=20,
                      inventory={}, known_objects=['O1', 'O2']),
            'c': dict(type='person', alive=True, location='Y', mood=0.9,
                      dissatisfaction=1, unmet=0, arrears=0, hours=30,
                      inventory={}, known_objects=[]),
            'd': dict(type='person', alive=False, location='Y', mood=0.1,
                      dissatisfaction=0, unmet=0, arrears=0, hours=0),
            'o': dict(type='organization', active=True, location='X'),
        },
        'money': {'a': 10000, 'b': 20000, 'c': 30000, 'd': 999999,
                  'BACKGROUND': 0},
        'children': {'m1': {'adult': None}, 'm2': {'adult': 'a'}},
        'objects': {
            'O1': dict(kind='tool', owner='a', creator='a', units=2,
                       price=1000),
            'O2': dict(kind='book', owner='b', creator='b', units=1,
                       price=3000),
            'O3': dict(kind='tool', owner='a', creator='c', units=3,
                       price=2000),
        },
        'institutions': {
            'g1': dict(kind='mutual_aid', status='active',
                       members=['a', 'b']),
            'g2': dict(kind='other', status='dissolved', members=[]),
        },
        'contracts': {
            'C1': dict(kind='cash_loan', lender='a', borrower='b',
                       amount=50, status='paid'),
            'C2': dict(kind='credit_sale', lender='b', borrower='c',
                       amount=70, status='open'),
        },
        'annual_counts': {
            '1': {'sale': 3, 'exchange_local': 2, 'payment': 4},
            '2': {'sale': 1, 'regional_trade': 5},
        },
        'metrics': {'sale_cents': 12345},
        'material_economy': dict(version=1, unit='commodity_provision_v1',
                                 quarters=[material_quarter()]),
        'requests': [
            dict(id='q1', status='innovation',
                 view={'origin': 'individual'}),
            dict(id='q2', status='expired_uninterpreted',
                 view={'origin': 'collective_practice'}),
            dict(id='q3', status='pending', view={'origin': 'individual'}),
        ],
        'choices': [{'source': 'upper'}, {'source': 'local'}],
        'responses': [{'status': 'registered'}, {'status': 'held'}],
        'residual_log': [{'site': 'creation_gate',
                          'kind': 'validation_failed'}],
        'innovations': [
            dict(status='implemented', origin='individual'),
            dict(status='recorded_only', origin='organization'),
        ],
        'extensions': {'x': {}},
        'reports': [{'upper_eligible': 2}, {'upper_eligible': 3}],
        'mechanism_stats': {'m1': dict(attempts=4, successes=3, failures=1)},
        'mechanism_catalog': {'version': 1, 'mechanisms': [{'id': 'm1'}]},
        'innovation_selection': {'mode': 'x'},
        'quasi_parameter_history': {'4': {'ordinary_credit_term': 4}},
        'sf_enabled': False, 'development_cycle': {'phase': 'off'},
        'ordinary_credit_term': 4, 'world_laws': {'version': 1},
        'emergence_version': 1,
    }


def custom_table():
    table = deepcopy(om.DEFAULT_CONVERSION_TABLE)
    table['version'] = 'observation-conversion-test-v2'
    table['cash']['index_units_per_source_unit'] = 0.02
    return table


class ObservationMetricsTests(unittest.TestCase):
    def setUp(self):
        self.w = fixture()
        self.result = om.snapshot(self.w)

    def test_core_values(self):
        m = self.result['metrics']
        self.assertEqual(m['population']['live_people'], 3)
        self.assertEqual(m['population']['live_organizations'], 1)
        self.assertEqual(m['population']['minors'], 1)
        self.assertEqual(m['sol']['value'], 200.0)
        self.assertFalse(m['sol']['is_welfare_measure'])
        self.assertEqual(m['material_state']['cash_by_location']['X']
                         ['median'], 150.0)
        self.assertEqual(m['material_state']['cash_by_location']['Y']
                         ['median'], 300.0)
        objects = m['material_state']['objects']
        self.assertEqual(objects['by_kind']['tool'],
                         dict(count=2, units=5, list_price_cents=3000))
        self.assertEqual(m['access']['inventory_holders'], 1)
        self.assertEqual(m['access']['known_object_holders'], 1)
        self.assertEqual(m['access']['live_people_in_active_institutions'], 2)
        self.assertEqual(m['access']['contract_participants'], 3)

    def test_material_and_economic_structure(self):
        material = self.result['metrics']['living_maintenance']
        self.assertEqual(material['status'], 'recorded')
        food = material['material_economy']['by_commodity']['food']
        self.assertEqual(food['fulfillment_rate'], 0.9)
        latest = material['material_economy']['latest_by_region']
        self.assertEqual(latest['R1']['commodities']['food']
                         ['stock_cover_quarters'], 0.4375)
        structure = self.result['economic_structure']
        self.assertEqual(structure['latest_year'], 2)
        self.assertEqual(structure['contracts']['by_status'],
                         {'open': 1, 'paid': 1})
        self.assertEqual(structure['contracts']['amount_by_status'],
                         {'paid': 50, 'open': 70})
        self.assertEqual(structure['transfer_composition']['cumulative'],
                         {'sale': 4, 'exchange_local': 2, 'payment': 4,
                          'regional_trade': 5})

    def test_read_only_and_no_world_mutation(self):
        before = deepcopy(self.w)
        om.snapshot(self.w, [om.DEFAULT_CONVERSION_TABLE, custom_table()])
        self.assertEqual(self.w, before)

    def test_conversion_table_version_and_yardstick_change(self):
        base = self.result['converted'][0]
        self.assertEqual(base['conversion_table_version'],
                         'observation-conversion-v1')
        self.assertEqual(base['converted_cash_balance_median'], 200.0)
        changed = om.snapshot(self.w, [custom_table()])
        self.assertEqual(changed['converted'][0]
                         ['converted_cash_balance_median'], 400.0)
        # The yardstick lives on the observer side: every non-derived
        # section is identical, and SOL keeps its native definition.
        for section in ('experiment_conditions', 'metrics',
                        'economic_structure', 'funnel'):
            self.assertEqual(self.result[section], changed[section])
        self.assertEqual(changed['metrics']['sol']['value'], 200.0)

    def test_resource_name_substitution_invariance(self):
        renamed = fixture()
        quarter = renamed['material_economy']['quarters'][0]
        for region in quarter['regions'].values():
            rows = region['commodities']
            rows['meal'] = rows.pop('food')
            rows['energy'] = rows.pop('fuel')
        table = deepcopy(om.DEFAULT_CONVERSION_TABLE)
        table['material']['weights'] = {'meal': 1.0, 'energy': 1.0,
                                        'goods': 1.0}
        result = om.snapshot(renamed, [table])
        self.assertEqual(result['converted'][0]
                         ['material_closing_stock_index_units'],
                         self.result['converted'][0]
                         ['material_closing_stock_index_units'])
        food = result['metrics']['material_state']['material_economy'][
            'by_commodity']['meal']
        self.assertEqual(food['fulfillment_rate'], 0.9)

    def test_funnel_records_missing_stage_as_missing(self):
        stages = {row['stage']: row for row in self.result['funnel']['stages']}
        self.assertEqual(stages['generation']['requests'], 3)
        self.assertEqual(stages['generation']['mechanism_stats']['m1']
                         ['successes'], 3)
        self.assertEqual(stages['recognition_and_understanding']
                         ['coverage'], 'not_recorded')
        self.assertEqual(stages['proposal_and_adoption']
                         ['upper_eligible_total'], 5)
        self.assertEqual(stages['execution_and_use']['implemented'], 1)
        self.assertEqual(stages['disappearance']['expired_uninterpreted'], 1)

    def test_experiment_conditions_record(self):
        conditions = self.result['experiment_conditions']
        self.assertEqual(conditions['seed'], 42)
        self.assertEqual(conditions['feature_versions'],
                         {'emergence_version': 1})
        self.assertEqual(conditions['mechanism_catalog']['mechanism_count'], 1)
        self.assertEqual(conditions['interventions']
                         ['quasi_parameter_latest']['values'],
                         {'ordinary_credit_term': 4})
        self.assertEqual(conditions['rng_streams']['count'], 2)
        self.assertEqual(len(conditions['digest']), 64)

    def test_data_dictionary_distinguishes_sol(self):
        dictionary = om.data_dictionary()
        self.assertIn('not a measure of welfare',
                      dictionary['sol']['definition'] +
                      dictionary['sol']['caveats'])
        self.assertIn('different quantity',
                      dictionary['converted_cash_balance_median']['caveats'])
        self.assertNotEqual(dictionary['sol']['definition'],
                            dictionary['converted_cash_balance_median']
                            ['definition'])

    def test_conversion_table_validation(self):
        bad = deepcopy(om.DEFAULT_CONVERSION_TABLE)
        bad['cash']['index_units_per_source_unit'] = 0
        with self.assertRaises(ValueError):
            om.validate_conversion_table(bad)
        bad = deepcopy(om.DEFAULT_CONVERSION_TABLE)
        del bad['material']
        with self.assertRaises(ValueError):
            om.validate_conversion_table(bad)

    def test_empty_world(self):
        result = om.snapshot({})
        self.assertIsNone(result['metrics']['sol']['value'])
        self.assertEqual(result['metrics']['living_maintenance']['status'],
                         'not_recorded')
        self.assertEqual(result['converted'][0]
                         ['converted_cash_balance_median'], None)


if __name__ == '__main__':
    unittest.main()
