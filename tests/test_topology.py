import unittest

from helpers import Shelf, machine
from prefetchgate.wire import Rejected


class TestTopology(Shelf, unittest.TestCase):
    def setUp(self):
        super().setUp()
        machine(self.db)
        self.args = {'host':'worker','expected':1,'event':'separate','logical':'alias','physical':'C','hex':'fEeD'}

    def test_two_addresses_report_one_physical_page(self):
        observed = self.call('resolve-batch',host='worker',logical=['alpha','alias','beta'])
        self.assertEqual(observed['physical_count'],2)
        self.assertEqual([item['physical'] for item in observed['identities']],['A','A','B'])

    def test_split_only_moves_requested_address(self):
        self.assertEqual(self.call('split',**self.args)['revision'],2)
        after = self.call('map',host='worker')
        self.assertEqual(after['aliases'],{'A':['alpha'],'B':['beta'],'C':['alias']})
        children = self.call('physical-pages',host='worker')['physical']
        self.assertEqual(children['C'],{'byte_count':2,'aliases':['alias'],'resident':False})

    def test_map_history_can_reconstruct_both_sides_of_split(self):
        self.call('split',**self.args)
        original = self.call('map-history',host='worker',revision=1)
        self.assertEqual(original['mapping']['alias'],'A')
        difference = self.call('map-compare',host='worker',**{'from':1,'to':2})
        self.assertEqual(difference['changes'],{'alias':{'before':'A','after':'C'}})
        lineage = self.call('map-lineage',host='worker',logical='alias')
        self.assertEqual((lineage['initial'],lineage['current']),('A','C'))

    def test_split_replay_keeps_original_revision(self):
        first = self.call('split',**self.args)
        self.assertEqual(first,self.call('split',**dict(self.args,hex='feed')))
        with self.assertRaisesRegex(Rejected,'split-conflict'):
            self.call('split',**dict(self.args,hex='abcd'))
        self.assertEqual(self.call('splits',host='worker')['events'],[first])

    def test_cannot_replace_old_physical_uid(self):
        with self.assertRaisesRegex(Rejected,'physical-uid-already-used'):
            self.call('split',**dict(self.args,physical='B'))
        self.assertEqual(self.call('map',host='worker')['revision'],1)

    def test_stale_expected_revision_and_unshared_id_fail(self):
        with self.assertRaisesRegex(Rejected,'unshared-logical'):
            self.call('split',**dict(self.args,logical='beta'))
        self.call('split',**self.args)
        with self.assertRaisesRegex(Rejected,'map-revision'):
            self.call('split',**dict(self.args,event='next',physical='D'))

    def test_unseen_uid_cannot_be_a_backing_alias(self):
        with self.assertRaisesRegex(Rejected,'unknown-physical'):
            self.call('host',host='new',mapping={'alpha':'D'},backing={'E':'1a'},fill_budget=1,rule_slots=1)
        self.assertEqual(self.call('map',host='worker')['revision'],1)

    def test_split_keeps_other_aliases_and_accumulates_backing_bytes(self):
        self.call('split',**self.args)
        diff = self.call('map-compare',host='worker',**{'from':1,'to':2})
        self.assertEqual(diff['unchanged'],['alpha','beta'])
        self.assertEqual(diff['changed_count'],1)
        self.assertEqual(self.call('physical-pages',host='worker')['backing_bytes'],5)
        self.assertEqual(self.call('resolve',host='worker',logical='alpha')['physical'],'A')

    def test_revision_window_cannot_be_read_backwards(self):
        self.call('split',**self.args)
        with self.assertRaisesRegex(Rejected,'map-revision-order'):
            self.call('map-compare',host='worker',**{'from':2,'to':1})
        with self.assertRaisesRegex(Rejected,'unknown-map-revision'):
            self.call('map-history',host='worker',revision=3)
