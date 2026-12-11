from fractions import Fraction
from itertools import combinations
from random import Random
import unittest

from helpers import Shelf, fitted, prepare, rows
from prefetchgate.pairfit.votes import weighted_order
from prefetchgate.wire import Rejected


class TestPairFit(Shelf, unittest.TestCase):
    def test_weighted_ties_and_concordance_are_distinct(self):
        card = fitted(self.db)
        slow = card['profile_metrics']['edge']['slow']
        self.assertEqual((slow['concordant'],slow['discordant'],slow['score_ties'],slow['target_ties']),(70,10,6,15))
        self.assertEqual(slow['agreement'],[73,86])

    def test_fast_head_has_all_non_tied_weight(self):
        card = fitted(self.db)
        self.assertEqual(card['total']['fast']['comparable'],86)
        self.assertEqual(card['total']['fast']['agreement'],[1,1])
        self.assertTrue(card['total']['fast']['all_eligible'])

    def test_fit_disallows_unsealed_calibration(self):
        prepare(self.db)
        with self.assertRaisesRegex(Rejected,'calibration-not-sealed'):
            self.call('fit',run='r')
        self.assertEqual(self.call('fit-history',run='r')['cards'],[])

    def test_target_ties_are_supportless(self):
        prepare(self.db)
        self.call('ingest',run='r',shard='one',rows=[dict(row,actual=4) for row in rows()])
        self.call('seal',run='r')
        card = self.call('fit',run='r')
        score = card['total']['fast']
        self.assertEqual(score['target_ties'],101)
        self.assertIsNone(score['agreement'])
        self.assertEqual(self.call('fit-rank',run='r',card=card['card'])['unsupported'],['fast','slow'])

    def test_card_and_gate_readback_uses_exact_threshold(self):
        card = fitted(self.db)
        stronger = self.call('fit',run='r',min_support=87,min_bps=9000)
        gates = self.call('fit-gates',run='r',card=stronger['card'])['profiles']['edge']
        self.assertEqual(gates['fast']['support_gap'],1)
        self.assertEqual(Fraction(*gates['slow']['score_gap']), Fraction(9,10)-Fraction(73,86))
        self.assertEqual(card,self.call('fit-card',run='r',card=card['card']))
        self.assertEqual(len(self.call('fit-history',run='r')['cards']),2)

    def test_counter_matches_small_direct_pair_enumeration(self):
        stream = Random(103)
        observations = [dict(actual=stream.randrange(4),weight=stream.randrange(1,13),
                             scores={'h':stream.randrange(-2,3)}) for _ in range(18)]
        outcome = [0,0,0,0]
        for left,right in combinations(observations,2):
            target = left['actual']-right['actual']
            prediction = left['scores']['h']-right['scores']['h']
            kind = 3 if target == 0 else 2 if prediction == 0 else int(target*prediction < 0)
            outcome[kind] += left['weight']*right['weight']
        tallied = weighted_order(observations,'h')
        self.assertEqual(outcome,[tallied.concordant,tallied.discordant,tallied.score_ties,tallied.target_ties])

    def test_fraction_threshold_respects_equality_and_no_rounding(self):
        fitted(self.db)
        exact = self.call('fit',run='r',min_agreement=[146,172])
        self.assertEqual(exact['limits']['min_agreement'],[73,86])
        self.assertTrue(exact['total']['slow']['all_eligible'])
        strict = self.call('fit',run='r',min_agreement=[7301,8600])
        self.assertFalse(strict['total']['slow']['all_eligible'])
        with self.assertRaisesRegex(Rejected,'ambiguous-accuracy-limit'):
            self.call('fit',run='r',min_agreement=[1,2],min_bps=5000)

    def test_zero_weight_and_masked_outliers_do_not_change_support(self):
        prepare(self.db)
        source = rows()
        invalid = [dict(source[1],id='mask',masked=True,weight=100),dict(source[3],id='zero',weight=0)]
        self.call('ingest',run='r',shard='combined',rows=source+invalid)
        self.call('seal',run='r')
        card = self.call('fit',run='r')
        self.assertEqual(self.call('fit-support',run='r',card=card['card'])['profiles'],{'edge':{'fast':86,'slow':86}})
