import unittest

from helpers import Shelf, prepare, rows
from prefetchgate.wire import Rejected


class TestCatalog(Shelf, unittest.TestCase):
    def test_normalizes_schema_before_retry(self):
        first = self.call('open',run='r',heads=['h2','h1'],profiles=['x','y'])
        again = self.call('open',run='r',heads=['h1','h2'],profiles=['y','x'])
        self.assertEqual(first,again)
        self.assertEqual(first['heads'],['h1','h2'])

    def test_conflicting_plan_is_transactional(self):
        original = prepare(self.db)
        alternate = dict(original,request='new')
        conflict = dict(original,demand='else')
        with self.assertRaisesRegex(Rejected,'request-plan-conflict'):
            self.call('schedule',run='r',requests=[alternate,conflict])
        self.assertEqual(self.call('catalog',run='r')['requests'],[original])

    def test_demand_identity_and_offsets_are_physical_inputs(self):
        prepare(self.db)
        scan = self.call('demand-coverage',run='r')['demand']['job']
        self.assertEqual(scan['positions'],{'fast':0})
        crosswalk = self.call('page-index',run='r')['logical']['beta']
        self.assertEqual([item['position'] for item in crosswalk],[1,0])

    def test_catalog_cannot_seal_without_measurements(self):
        prepare(self.db)
        with self.assertRaisesRegex(Rejected,'calibration-incomplete'):
            self.call('seal',run='r')
        self.assertIsNone(self.call('run-status',run='r')['frozen'])

    def test_successful_seal_accepts_read_only_schedule_retry(self):
        job = prepare(self.db)
        self.call('ingest',run='r',shard='source',rows=rows())
        frozen = self.call('seal',run='r')
        self.assertEqual(frozen['logical_pages'],['alpha','beta'])
        self.assertEqual(self.call('schedule',run='r',requests=[job])['added'],[])
        with self.assertRaisesRegex(Rejected,'calibration-frozen'):
            self.call('schedule',run='r',requests=[dict(job,request='altered')])
        self.assertEqual(self.call('seal',run='r'),frozen)

    def test_unknown_profile_cannot_create_work(self):
        spec = prepare(self.db)
        with self.assertRaisesRegex(Rejected,'profile-outside-catalog'):
            self.call('schedule',run='r',requests=[dict(spec,profile='new')])
        self.assertEqual(self.call('request',run='r',request='job')['work'],spec)

    def test_scope_and_empty_demand_lists_are_visible(self):
        spec = prepare(self.db)
        self.call('schedule',run='r',requests=[dict(spec,request='next',demand='missing')])
        coverage = self.call('demand-coverage',run='r',profile='edge')['demand']
        self.assertEqual(coverage['job']['heads_without_demand'],['slow'])
        self.assertEqual(coverage['next']['positions'],{})
        self.assertEqual(coverage['next']['heads_without_demand'],['fast','slow'])

    def test_open_run_does_not_accept_conflicting_head_set(self):
        prepare(self.db)
        with self.assertRaisesRegex(Rejected,'catalog-conflict'):
            self.call('open',run='r',profiles=['edge'],heads=['other'])
        catalog = self.call('catalog',run='r')
        self.assertEqual(catalog['schema']['heads'],['fast','slow'])

    def test_empty_catalog_and_duplicate_profile_are_distinct_faults(self):
        with self.assertRaisesRegex(Rejected,'empty-catalog'):
            self.call('open',run='r',profiles=[],heads=['h'])
        with self.assertRaisesRegex(Rejected,'duplicate-name'):
            self.call('open',run='r',profiles=['x','x'],heads=['h'])
        self.call('open',run='r',profiles=['x'],heads=['h'])
        self.assertEqual(self.call('catalog',run='r')['schema']['profiles'],['x'])
