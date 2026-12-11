import unittest

from helpers import Shelf, fitted, rows, prepare
from prefetchgate.wire import Rejected


class TestPolicies(Shelf, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.card = fitted(self.db)

    def sign(self,label='signed',policy='static'):
        return self.call('commission',run='r',card=self.card['card'],rule=label,policy=policy)

    def test_static_selects_best_qualified_head(self):
        rule = self.sign()
        self.assertEqual(rule['selection'],{'edge':'fast'})
        self.assertEqual(rule['rule_pages'],['fast'])
        self.assertEqual(self.call('preview',rule='signed',request='job')['order'],['alpha','beta'])

    def test_profile_rule_and_golden_rule_are_separately_signed(self):
        one = self.sign()
        two = self.sign('local','per-profile')
        self.assertNotEqual(one['signature'],two['signature'])
        self.assertEqual(one['selection'],two['selection'])
        self.assertEqual(self.call('rule-diff',left='signed',right='local')['differences'],[])

    def test_manual_order_is_exactly_what_gets_loaded(self):
        self.call('manual',run='r',rule='field',selection={'edge':'slow'})
        self.assertEqual(self.call('preview',rule='field',request='job')['order'],['beta'])
        compare = self.call('rule-diff',left='field',right=self.sign()['rule'])
        self.assertEqual(compare['differences'][0]['request'],'job')
        self.assertEqual(compare['differences'][0]['first_top'],'beta')
        self.assertEqual(compare['differences'][0]['second_top'],'alpha')

    def test_cannot_overwrite_a_signed_rule(self):
        existing = self.sign()
        self.assertEqual(self.sign(),existing)
        with self.assertRaisesRegex(Rejected,'rule-conflict'):
            self.call('manual',run='r',rule='signed',selection={'edge':'slow'})
        self.assertEqual(self.call('rule',rule='signed'),existing)

    def test_missing_support_cannot_be_deployed(self):
        unsupported = self.call('fit',run='r',min_support=100000)
        with self.assertRaisesRegex(Rejected,'no-static-head'):
            self.call('commission',run='r',card=unsupported['card'],rule='blank',policy='static')
        with self.assertRaisesRegex(Rejected,'no-profile-head'):
            self.call('commission',run='r',card=unsupported['card'],rule='blank',policy='per-profile')
        self.assertEqual(self.call('rule-registry',run='r')['rules'],[])

    def test_head_resource_check_and_active_work(self):
        self.sign()
        self.assertFalse(self.call('rule-capacity',rule='signed',loaded=['slow'],slots=1)['fits'])
        self.assertEqual(self.call('rule-capacity',rule='signed',loaded=['fast'],slots=1)['need_loading'],[])
        fast = self.call('rule-head',rule='signed',head='fast')
        self.assertTrue(fast['active'])
        self.assertEqual(fast['work'][0]['demand'],'alpha')
        self.assertFalse(self.call('rule-head',rule='signed',head='slow')['active'])

    def test_card_of_different_run_cannot_be_applied(self):
        other = fitted(self.db,run='second')
        self.assertNotEqual(other['card'],self.card['card'])
        with self.assertRaisesRegex(Rejected,'unknown-fit'):
            self.call('commission',run='second',card=self.card['card'],rule='new',policy='static')

    def test_one_policy_reports_no_blank_head_assignments(self):
        self.sign()
        result = self.call('head-impact',rule='signed')
        self.assertEqual(result['pages'],['fast'])
        self.assertEqual(result['head_requests'],{'fast':['job']})
        saved = self.call('rule-registry',run='r')['rules']
        self.assertEqual(saved[0]['signature'],self.call('rule',rule='signed')['signature'])

    def test_manual_head_must_belong_to_run(self):
        with self.assertRaisesRegex(Rejected,'unknown-head'):
            self.call('manual',run='r',rule='z',selection={'edge':'missing'})
        self.assertEqual(self.call('rule-registry',run='r')['rules'],[])
