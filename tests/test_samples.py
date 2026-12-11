import unittest

from helpers import Shelf, prepare, rows
from prefetchgate.wire import Rejected


class TestSamples(Shelf, unittest.TestCase):
    def setUp(self):
        super().setUp()
        prepare(self.db)
        self.rows = rows()

    def add(self, key, records):
        return self.call('ingest',run='r',shard=key,rows=records)

    def test_normalizes_duplicate_and_reordered_rows(self):
        receipt = self.add('one',self.rows)
        self.assertEqual(receipt,self.add('one',self.rows[::-1]+self.rows[:1]))
        self.assertEqual(receipt['valid_weight'],17)

    def test_overlap_counts_only_new_identities(self):
        self.add('part-a',self.rows[:3])
        take = self.add('part-b',self.rows[2:])
        self.assertEqual((take['accepted'],take['already_known']),(1,1))
        original = self.call('sample',run='r',id='edge2')
        self.assertEqual(original['shards'],['part-a','part-b'])
        overlap = self.call('shard-overlap',run='r',first='part-a',second='part-b')
        self.assertEqual(overlap['common'],['edge2'])

    def test_conflict_in_one_row_rolls_back_whole_part(self):
        self.add('one',self.rows[:1])
        with self.assertRaisesRegex(Rejected,'sample-conflict'):
            self.add('two',[self.rows[1],dict(self.rows[0],actual=-5)])
        self.assertEqual(self.call('run-status',run='r')['sample_count'],1)
        with self.assertRaisesRegex(Rejected,'unknown-shard'):
            self.call('shard',run='r',shard='two')

    def test_masks_and_zero_weights_are_separately_auditable(self):
        observations = [self.rows[0],dict(self.rows[1],masked=True),dict(self.rows[2],weight=0)]
        self.add('one',observations)
        sample = self.call('samples',run='r')['stats']['edge']
        self.assertEqual(sample,dict(observed=3,masked=1,zero_weight=1,supported=1,weight=2,levels=1))
        hist = self.call('histograms',run='r',profile='edge',head='slow')
        self.assertEqual(hist['actual'],[dict(actual=1,weight=2,identities=['edge0'],distinct=1)])
        self.assertEqual(hist['scores'][-1],dict(score=7,present=2,weight=2,excluded=1))

    def test_after_seal_alias_part_does_not_extend_provenance(self):
        original = self.add('one',self.rows)
        self.call('seal',run='r')
        self.assertEqual(self.add('one',self.rows),original)
        with self.assertRaisesRegex(Rejected,'calibration-frozen'):
            self.add('later',self.rows)
        self.assertEqual(self.call('shard-inventory',run='r')['recorded_rows'],4)

    def test_false_integer_cannot_be_a_weight(self):
        with self.assertRaisesRegex(Rejected,'invalid-number'):
            self.add('one',[dict(self.rows[0],weight=True)])

    def test_benefit_buckets_keep_equal_observed_identities(self):
        self.add('observed',self.rows)
        result = self.call('histograms',run='r',profile='edge',head='fast')
        self.assertEqual(result['records'],4)
        self.assertEqual(result['actual'][1],dict(actual=2,weight=8,distinct=2,identities=['edge1','edge2']))
        self.assertIsNone(result['seal'])

    def test_malformed_second_row_cannot_create_a_part(self):
        with self.assertRaisesRegex(Rejected,'invalid-fields'):
            self.add('bad',[self.rows[0],dict(self.rows[1],scores={'fast':0})])
        census = self.call('shard-inventory',run='r')
        self.assertEqual(census['recorded_rows'],0)
        self.assertEqual(census['parts'],{})

    def test_sample_view_retains_validity_under_filtered_inventory(self):
        masked = [dict(self.rows[0],masked=True),self.rows[1]]
        self.add('one',masked)
        selected = self.call('samples',run='r',profile='edge')
        self.assertEqual((selected['included'],selected['excluded']),(1,1))
        empty = self.call('samples',run='r',profile='else')
        self.assertEqual((empty['facts'],empty['included'],empty['excluded']), ([],0,0))
