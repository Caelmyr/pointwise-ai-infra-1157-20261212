import unittest

from helpers import Shelf, fitted, machine, worker
from prefetchgate.wire import Rejected


class TestCache(Shelf, unittest.TestCase):
    def step(self,event='read',count=1):
        return self.call('step',host='worker',request='job',event=event,count=count)

    def test_first_read_changes_actual_residency(self):
        worker(self.db)
        before = self.call('residency',host='worker',logical=['alpha','alias'])
        self.assertEqual(before['hits'],0)
        fetched = self.step()['sent'][0]
        self.assertEqual(fetched['hex'],'0caf')
        after = self.call('residency',host='worker',logical=['alpha','alias'])
        self.assertEqual(after['hits'],2)
        self.assertEqual(self.call('cache',host='worker')['resident_bytes'],2)

    def test_physical_page_and_original_dma_are_checkable(self):
        worker(self.db)
        self.step()
        detail = self.call('dma',host='worker',dma=1)['entry']
        cached = self.call('cached-page',host='worker',physical='A')['entry']
        self.assertEqual(detail,cached)
        self.assertEqual(detail['reason'],'job')
        self.assertEqual(detail['map_revision'],1)

    def test_budget_limits_distinct_pages_in_original_path(self):
        worker(self.db,budget=1)
        outcome = self.step(count=2)
        self.assertEqual([page['hex'] for page in outcome['sent']],['0caf'])
        self.assertEqual(outcome['held']['basis']['logical'],'beta')
        self.assertEqual(self.call('cache',host='worker')['remaining'],0)
        self.assertEqual(self.call('dma-cost',host='worker',reason='job')['groups']['job']['fills'],1)

    def test_demand_miss_has_no_bytes_and_does_not_fill(self):
        worker(self.db)
        shown = self.call('demand',host='worker',request='job')
        self.assertEqual(shown['state'],'miss')
        self.assertIsNone(shown['hex'])
        self.assertEqual(self.call('fills',host='worker')['rows'],[])

    def test_prefetch_trace_can_be_paginated_without_replaying(self):
        worker(self.db)
        self.step(count=2)
        first = self.call('fills',host='worker',count=1)
        page = self.call('fills',host='worker',start=first['next'])
        self.assertEqual((first['rows'][0]['dma'],page['rows'][0]['dma']),(1,2))
        self.assertIsNone(page['next'])
        dump = self.call('physical-output',host='worker')
        self.assertEqual(dump['by_revision'],{'1':{'bytes':3,'fills':2}})

    def test_load_cost_is_explicit_and_does_not_debit_dma(self):
        numeric = fitted(self.db)
        machine(self.db, budget=0)
        self.call('commission',run='r',card=numeric['card'],rule='r1',policy='static')
        first = self.call('warm',host='worker',rule='r1')
        repeated = self.call('warm',host='worker',rule='r1')
        self.assertEqual(first['loaded'],['fast'])
        self.assertEqual(repeated['loaded'],[])
        self.assertEqual(self.call('head-capacity',host='worker')['remaining_slots'],1)
        self.assertEqual(self.call('cache',host='worker')['used_fills'],0)

    def test_rejected_routing_change_preserves_original_residency(self):
        worker(self.db)
        self.call('manual',run='r',rule='another',selection={'edge':'slow'})
        with self.assertRaisesRegex(Rejected,'host-already-loaded'):
            self.call('warm',host='worker',rule='another')
        self.assertEqual(self.call('head-capacity',host='worker')['active'],['fast'])

    def test_logical_residency_follows_new_physical_image_after_split(self):
        worker(self.db)
        self.step()
        before = self.call('physical-output',host='worker')
        self.call('split',host='worker',expected=1,event='split',logical='alias',physical='C',hex='12')
        changed = self.call('residency',host='worker',logical=['alias','alpha'])
        self.assertEqual(changed['logical_count'],2)
        self.assertEqual([answer['state'] for answer in changed['residency']],['miss','hit'])
        self.assertEqual(self.call('physical-output',host='worker'),before)

    def test_page_origin_checks_missing_dma(self):
        worker(self.db)
        with self.assertRaisesRegex(Rejected,'unknown-dma'):
            self.call('dma',host='worker',dma=1)
        self.assertEqual(self.call('head-capacity',host='worker')['loaded_count'],1)
