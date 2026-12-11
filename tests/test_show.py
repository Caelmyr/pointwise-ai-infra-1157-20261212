"""End-to-end regressions for the show fixtures and the deployment story.

These pin down four things the original engine got wrong:

* weighted pair support must span collectors, not one shard at a time;
* the default production admission needs no caller-chosen ``policy``;
* a shared physical page is actually filled once;
* a split freezes the old image so a later position cannot inherit old bytes.
"""
from fractions import Fraction
import json
from pathlib import Path
import unittest

from helpers import Shelf, call

from prefetchgate.archive import Archive

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


ROWS = load('show-rows.json')
CONFIG = load('show-config.json')
REQUESTS = load('show-requests.json')
HOST = load('show-host.json')
MANUAL = load('manual-card.json')
SPLIT = load('split-sibling.json')


def opened(db):
    call(db, 'open', **CONFIG)
    call(db, 'schedule', **REQUESTS)


def sealed(db, parts=('all',)):
    opened(db)
    for name in parts:
        rows = ROWS if name == 'all' else [row for row in ROWS if row['id'].startswith(name)]
        call(db, 'ingest', run='show', shard=name, rows=rows)
    call(db, 'seal', run='show')
    return call(db, 'fit', run='show', min_support=6, min_bps=6666)


class TestShowFit(Shelf, unittest.TestCase):
    def test_every_candidate_reports_support_and_score_per_profile(self):
        card = sealed(self.db)
        edge = card['profile_metrics']['edge']
        self.assertEqual((edge['plain']['comparable'], edge['plain']['agreement']), (6, [1, 1]))
        self.assertEqual((edge['tuned']['comparable'], edge['tuned']['agreement']), (6, [5, 6]))
        wide = card['profile_metrics']['wide']
        self.assertEqual((wide['plain']['agreement'], wide['tuned']['agreement']), ([2, 3], [1, 1]))
        # Support is reported under an explicit comparable alias on every card.
        for metrics in card['profile_metrics'].values():
            for detail in metrics.values():
                self.assertEqual(detail['support'], detail['comparable'])

    def test_pooled_ranking_agrees_with_observed_benefit_order(self):
        card = sealed(self.db)
        self.assertEqual(Fraction(*card['total']['tuned']['agreement']),
                         Fraction(11, 12))
        self.assertGreater(Fraction(*card['total']['tuned']['agreement']),
                           Fraction(*card['total']['plain']['agreement']))

    def test_fit_is_invariant_to_how_collectors_were_split(self):
        whole = sealed(self.db)
        split_db = Archive(':memory:')
        self.addCleanup(split_db.close)
        opened(split_db)
        for index, row in enumerate(ROWS):
            call(split_db, 'ingest', run='show', shard=f's{index}', rows=[row])
        call(split_db, 'seal', run='show')
        self.assertEqual(call(split_db, 'fit', run='show', min_support=6, min_bps=6666), whole)

    def test_masks_and_zero_weight_only_stay_in_the_ledger(self):
        base = sealed(self.db)
        other = Archive(':memory:')
        self.addCleanup(other.close)
        opened(other)
        extra = [dict(ROWS[0], id='mask', masked=True, weight=99),
                 dict(ROWS[1], id='zero', weight=0)]
        call(other, 'ingest', run='show', shard='all', rows=ROWS + extra)
        call(other, 'seal', run='show')
        noisy = call(other, 'fit', run='show', min_support=6, min_bps=6666)
        self.assertEqual(noisy['profile_metrics'], base['profile_metrics'])
        self.assertEqual(noisy['total'], base['total'])
        stats = call(other, 'samples', run='show')['stats']
        self.assertEqual((stats['edge']['masked'], stats['edge']['zero_weight']), (2, 1))
        self.assertEqual(stats['wide']['zero_weight'], 1)

    def test_support_and_score_direction_match_observed_benefit(self):
        from prefetchgate.pairfit.votes import weighted_order

        # High observed benefit must pair with the higher candidate score.
        aligned = [dict(id='a', profile='edge', weight=1, actual=1, scores={'slow': 1, 'fast': 1}),
                   dict(id='b', profile='edge', weight=1, actual=2, scores={'slow': 5, 'fast': 5})]
        good = weighted_order(aligned, 'fast')
        self.assertEqual((good.concordant, good.discordant, good.score_ties, good.target_ties), (1, 0, 0, 0))
        # Invert only the order of the score relation to force a discordance.
        swapped = weighted_order([aligned[0], dict(aligned[1], scores={'slow': 0, 'fast': 0})], 'fast')
        self.assertEqual((swapped.concordant, swapped.discordant), (0, 1))
        # Equal benefits are excluded from comparable support and land in ties.
        tied = aligned + [dict(id='c', profile='edge', weight=2, actual=2, scores={'slow': 9, 'fast': 9})]
        tally = weighted_order(tied, 'fast')
        self.assertEqual(tally.target_ties, 2)
        self.assertEqual(tally.comparable, 3)


class TestProductionAdmission(Shelf, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.card = sealed(self.db)

    def test_deploy_needs_no_caller_policy_and_promises_a_shared_head(self):
        rule = call(self.db, 'deploy', run='show', card=self.card['card'], rule='prod')
        self.assertEqual(rule['policy'], 'adaptive')
        self.assertEqual(rule['selection'], {'edge': 'tuned', 'wide': 'tuned'})
        self.assertEqual(rule['rule_pages'], ['tuned'])
        # Each served profile keeps at least six comparable units and two thirds
        # paired accuracy.
        for profile, detail in rule['evidence']['profiles'].items():
            self.assertGreaterEqual(detail['support'], 6)
            self.assertGreaterEqual(Fraction(*detail['agreement']), Fraction(2, 3))
        self.assertEqual(call(self.db, 'deploy', run='show', card=self.card['card'], rule='prod'), rule)

    def test_named_policies_and_manual_card_are_unchanged(self):
        static = call(self.db, 'commission', run='show', card=self.card['card'], rule='g', policy='static')
        per = call(self.db, 'commission', run='show', card=self.card['card'], rule='pp', policy='per-profile')
        self.assertEqual((static['selection'], static['rule_pages']), ({'edge': 'tuned', 'wide': 'tuned'}, ['tuned']))
        self.assertEqual((per['selection'], per['rule_pages']),
                         ({'edge': 'plain', 'wide': 'tuned'}, ['plain', 'tuned']))
        manual = call(self.db, 'manual', **MANUAL)
        self.assertEqual(manual['selection'], {'edge': 'tuned', 'wide': 'tuned'})
        self.assertEqual(call(self.db, 'rule', rule='manual'), manual)

    def test_deploy_refuses_a_stale_card(self):
        from prefetchgate.wire import Rejected
        with self.assertRaisesRegex(Rejected, 'unknown-fit'):
            call(self.db, 'deploy', run='show', card='0' * 64, rule='bad')


class TestShowHost(Shelf, unittest.TestCase):
    def deploy(self, budget=HOST['fill_budget']):
        self.card = sealed(self.db)
        call(self.db, 'host', **dict(HOST, fill_budget=budget))
        return call(self.db, 'deploy', run='show', card=self.card['card'], rule='prod')

    def test_real_workers_prefetch_one_position_and_read_first_demand(self):
        rule = self.deploy()
        loaded = call(self.db, 'warm', host='host', rule=rule['rule'])
        self.assertEqual(loaded['loaded'], ['tuned'])
        outcomes = {}
        for request in ('edge-work', 'wide-work'):
            call(self.db, 'begin', host='host', rule='prod', request=request)
            step = call(self.db, 'step', host='host', request=request, event=request, count=1)
            demand = call(self.db, 'demand', host='host', request=request)
            outcomes[request] = (step, demand)
        # edge-work stages e2 (B); wide-work stages w1 (C) and its demand hits.
        self.assertEqual(outcomes['edge-work'][0]['sent'][0]['hex'], '6262')
        self.assertEqual(outcomes['edge-work'][1]['state'], 'miss')
        self.assertEqual(outcomes['wide-work'][0]['sent'][0]['hex'], '6363')
        self.assertEqual(outcomes['wide-work'][1]['state'], 'hit')
        self.assertEqual(outcomes['wide-work'][1]['hex'], '6363')
        # Two distinct pages, two real fills, no rule-page debit.
        self.assertEqual(call(self.db, 'cache', host='host')['used_fills'], 2)
        self.assertEqual(call(self.db, 'cache', host='host')['loaded_heads'], ['tuned'])
        self.assertEqual(call(self.db, 'head-capacity', host='host')['loaded_count'], 1)

    def test_per_profile_rule_costs_an_extra_rule_page_but_wins_accuracy(self):
        self.card = sealed(self.db)
        call(self.db, 'host', **HOST)
        call(self.db, 'commission', run='show', card=self.card['card'], rule='pp', policy='per-profile')
        loaded = call(self.db, 'warm', host='host', rule='pp')
        self.assertEqual(loaded['loaded'], ['plain', 'tuned'])
        call(self.db, 'begin', host='host', rule='pp', request='edge-work')
        step = call(self.db, 'step', host='host', request='edge-work', event='e', count=1)
        # plain order starts at e1 which hits the first demand directly.
        self.assertEqual(step['sent'][0]['hex'], '6161')
        self.assertEqual(call(self.db, 'demand', host='host', request='edge-work')['state'], 'hit')


CLEAN = {'host': 'clean', 'backing': {'A': '6161', 'B': '6262', 'C': '6363'},
         'mapping': {'lead': 'A', 'sibling': 'A', 'spare': 'B'},
         'fill_budget': 2, 'rule_slots': 2}


class TestAliasDelivery(Shelf, unittest.TestCase):
    def prepare(self):
        self.card = sealed(self.db)
        call(self.db, 'host', **CLEAN)
        call(self.db, 'manual', **MANUAL)
        call(self.db, 'warm', host='clean', rule='manual')
        call(self.db, 'begin', host='clean', rule='manual', request='alias-work')

    def test_shared_physical_page_fills_once(self):
        self.prepare()
        first = call(self.db, 'step', host='clean', request='alias-work', event='first', count=1)
        second = call(self.db, 'step', host='clean', request='alias-work', event='second', count=2)
        self.assertEqual(first['sent'][0]['hex'], '6161')
        self.assertEqual((second['sent'][0]['hex'], second['sent'][0]['shared'], second['sent'][0]['fill']),
                         ('6161', True, False))
        receipts = call(self.db, 'fills', host='clean')['rows']
        self.assertEqual([(row['physical'], row['hex']) for row in receipts], [('A', '6161'), ('B', '6262')])
        self.assertEqual(call(self.db, 'cache', host='clean')['used_fills'], 2)

    def test_split_between_positions_delivers_fresh_bytes_and_keeps_history(self):
        self.prepare()
        first = call(self.db, 'step', host='clean', request='alias-work', event='first', count=1)
        moved = call(self.db, 'split', **dict(SPLIT, host='clean'))
        self.assertEqual((moved['from'], moved['to'], moved['revision']), ('A', 'E', 2))
        second = call(self.db, 'step', host='clean', request='alias-work', event='second', count=4)
        # Position 1 is the freshly separated sibling image, not the shared A.
        self.assertEqual((second['sent'][0]['basis']['logical'], second['sent'][0]['hex']),
                         ('sibling', '6e65'))
        self.assertEqual(second['sent'][0]['basis']['physical'], 'E')
        # Position 2 has no budget left and stays queued; it never overtakes 1.
        self.assertEqual(second['held']['position'], 2)
        self.assertEqual(call(self.db, 'outstanding', host='clean', request='alias-work')['outstanding'],
                         [{'position': 2, 'logical': 'spare'}])
        # The split charges one DMA for E and never re-charges A.
        receipts = call(self.db, 'fills', host='clean')['rows']
        self.assertEqual([(row['dma'], row['physical'], row['hex']) for row in receipts],
                         [(1, 'A', '6161'), (2, 'E', '6e65')])
        output = call(self.db, 'output', host='clean', request='alias-work')['pages']
        self.assertEqual([(page['logical'], page['physical'], page['hex']) for page in output],
                         [('lead', 'A', '6161'), ('sibling', 'E', '6e65')])
        # The first demand now reads the delivered sibling bytes.
        self.assertEqual(call(self.db, 'demand', host='clean', request='alias-work')['hex'], '6e65')

    def test_repeat_step_after_split_keeps_original_receipt(self):
        self.prepare()
        first = call(self.db, 'step', host='clean', request='alias-work', event='first', count=1)
        call(self.db, 'split', **dict(SPLIT, host='clean'))
        self.assertEqual(call(self.db, 'step', host='clean', request='alias-work', event='first', count=1), first)
        self.assertEqual(call(self.db, 'receipt', host='clean', event='first'), first)
        self.assertEqual(call(self.db, 'cache', host='clean')['used_fills'], 1)


class TestCrossProcessReadback(Shelf, unittest.TestCase):
    def test_new_process_reads_delivery_and_events(self):
        import os
        from tempfile import TemporaryDirectory
        import subprocess
        import sys
        from pathlib import Path as Pathlib

        with TemporaryDirectory() as root:
            path = Pathlib(root) / 'show.sqlite'
            saved = Archive(path)
            self.card = sealed(saved)
            call(saved, 'host', **CLEAN)
            call(saved, 'manual', **MANUAL)
            call(saved, 'warm', host='clean', rule='manual')
            call(saved, 'begin', host='clean', rule='manual', request='alias-work')
            expected = call(saved, 'step', host='clean', request='alias-work', event='first', count=1)
            call(saved, 'split', **dict(SPLIT, host='clean'))
            saved.close()
            env = dict(os.environ, PYTHONPATH=str(Pathlib(__file__).resolve().parents[1] / 'src'))
            command = [sys.executable, '-B', '-m', 'prefetchgate', '--db', str(path),
                       'receipt', json.dumps({'host': 'clean', 'event': 'first'})]
            read = subprocess.run(command, env=env, text=True, capture_output=True, timeout=8, check=True)
            self.assertEqual(json.loads(read.stdout), expected)


class TestRunbook(Shelf, unittest.TestCase):
    def test_production_scenario_compares_rule_pages_and_demand_hits(self):
        from prefetchgate.runbook import production

        result = production()
        shared = result['shared_head']
        self.assertEqual(shared['rule']['rule_pages'], ['tuned'])
        self.assertEqual(shared['loaded']['loaded'], ['tuned'])
        self.assertEqual(shared['workers']['wide-work']['first_demand']['state'], 'hit')
        self.assertEqual(shared['workers']['edge-work']['first_demand']['state'], 'miss')
        self.assertEqual(shared['cache']['used_fills'], 2)
        per = result['per_profile']
        self.assertEqual(per['rule']['rule_pages'], ['plain', 'tuned'])
        self.assertEqual(per['workers']['edge-work']['first_demand']['state'], 'hit')
        self.assertEqual(per['workers']['wide-work']['first_demand']['state'], 'hit')
        # The per-profile rule spends one extra rule page per standing head but
        # both workers now land their first demand in one prefetch position.
        self.assertGreater(len(per['rule']['rule_pages']), len(shared['rule']['rule_pages']))

    def test_alias_scenario_shares_then_separates(self):
        from prefetchgate.runbook import alias

        result = alias()
        one = result['run_one']
        # Shared page: one fill, second alias is a shared hit at the same DMA.
        self.assertEqual([row['physical'] for row in one['fills']], ['A', 'B'])
        alias_hit = one['step']['sent'][1]
        self.assertEqual((alias_hit['shared'], alias_hit['fill'], alias_hit['dma']), (True, False, 1))
        two = result['run_two']
        restarted = two['restarted_step']['sent']
        self.assertEqual([(row['basis']['logical'], row['basis']['physical'], row['hex']) for row in restarted],
                         [('sibling', 'E', '6e65')])
        self.assertEqual(two['restarted_step']['held']['position'], 2)
        self.assertEqual([row['physical'] for row in two['fills']], ['A', 'E'])
        # The already-delivered first position is untouched, and the demand
        # read now returns the fresh split bytes.
        self.assertEqual(two['receipt']['sent'][0]['hex'], '6161')
        self.assertEqual(two['demand']['hex'], '6e65')
        self.assertEqual(two['outstanding']['outstanding'], [{'logical': 'spare', 'position': 2}])


if __name__ == '__main__':
    unittest.main()
