"""Reproducible end-to-end deployments over the shipped ``show`` fixtures.

Two scenarios exercise the whole path with the same sealed card:

``production``
    Fit the show calibration, admit a default rule without naming a policy,
    provision ``show-host.json``, and let the real ``edge-work`` and
    ``wide-work`` workers prefetch one position apiece before their first
    demand read.  Reported alongside a per-profile rule that keeps a better
    head per profile, so rule pages and demand hits can be compared.

``alias``
    On a clean host with its own budget, deliver ``alias-work`` twice.  The
    first run keeps the shared physical page (one DMA).  The second splits
    ``sibling`` mid-delivery, restarts the delivery in a fresh process, and
    shows the fresh bytes, the retained old receipt and the held tail.
"""
from pathlib import Path

from .archive import Archive
from .routes import apply
from .wire import Rejected

FIXTURES = Path(__file__).resolve().parents[2] / 'fixtures'


def load(name):
    import json

    return json.loads((FIXTURES / name).read_text())


def _fit(archive):
    rows, config, requests = load('show-rows.json'), load('show-config.json'), load('show-requests.json')
    apply(archive, 'open', config)
    apply(archive, 'schedule', requests)
    for index, row in enumerate(rows):
        apply(archive, 'ingest', {'run': 'show', 'shard': f'part-{index}', 'rows': [row]})
    apply(archive, 'seal', {'run': 'show'})
    return apply(archive, 'fit', {'run': 'show', 'min_support': 6, 'min_bps': 6666})


def production():
    archive = Archive(':memory:')
    try:
        card = _fit(archive)
        host = load('show-host.json')
        apply(archive, 'host', host)
        rule = apply(archive, 'deploy', {'run': 'show', 'card': card['card'], 'rule': 'production'})
        loaded = apply(archive, 'warm', {'host': 'host', 'rule': 'production'})
        workers = {}
        for request in ('edge-work', 'wide-work'):
            apply(archive, 'begin', {'host': 'host', 'rule': 'production', 'request': request})
            step = apply(archive, 'step', {'host': 'host', 'request': request, 'event': request, 'count': 1})
            demand = apply(archive, 'demand', {'host': 'host', 'request': request})
            workers[request] = {'prefetch': step['sent'], 'held': step['held'],
                                'first_demand': demand, 'remaining': step['remaining']}
        shared = {'rule': rule, 'loaded': loaded, 'workers': workers,
                  'cache': apply(archive, 'cache', {'host': 'host'}),
                  'fills': apply(archive, 'fills', {'host': 'host'})['rows']}

        alternative = Archive(':memory:')
        try:
            alt_card = _fit(alternative)
            apply(alternative, 'host', host)
            per = apply(alternative, 'commission', {'run': 'show', 'card': alt_card['card'],
                                                   'rule': 'per-profile', 'policy': 'per-profile'})
            alt_loaded = apply(alternative, 'warm', {'host': 'host', 'rule': 'per-profile'})
            alt = {}
            for request in ('edge-work', 'wide-work'):
                apply(alternative, 'begin', {'host': 'host', 'rule': 'per-profile', 'request': request})
                step = apply(alternative, 'step', {'host': 'host', 'request': request,
                                                   'event': request, 'count': 1})
                alt[request] = {'prefetch': step['sent'],
                                'first_demand': apply(alternative, 'demand', {'host': 'host', 'request': request})}
            per_rule = {'rule': per, 'loaded': alt_loaded, 'workers': alt,
                        'cache': apply(alternative, 'cache', {'host': 'host'})}
        finally:
            alternative.close()
        return {'card': card, 'shared_head': shared, 'per_profile': per_rule}
    finally:
        archive.close()


def _clean_db(path):
    """A host image identical to the first run, with its budget intact."""
    archive = Archive(path)
    try:
        _fit(archive)
        clean = {'host': 'clean', 'backing': {'A': '6161', 'B': '6262'}, 'mapping':
                 {'lead': 'A', 'sibling': 'A', 'spare': 'B'}, 'fill_budget': 2, 'rule_slots': 2}
        apply(archive, 'host', clean)
        apply(archive, 'manual', load('manual-card.json'))
        apply(archive, 'warm', {'host': 'clean', 'rule': 'manual'})
        apply(archive, 'begin', {'host': 'clean', 'rule': 'manual', 'request': 'alias-work'})
    finally:
        archive.close()


def alias():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as root:
        one_path = Path(root) / 'run-one.sqlite'
        two_path = Path(root) / 'run-two.sqlite'
        _clean_db(one_path)
        _clean_db(two_path)

        # Run one: fill the whole order without a split.  The shared page is
        # one DMA; the second alias reports a shared hit with no new charge.
        run_one = Archive(one_path)
        try:
            one = apply(run_one, 'step', {'host': 'clean', 'request': 'alias-work', 'event': 'one-all', 'count': 4})
            run_one_pages = apply(run_one, 'output', {'host': 'clean', 'request': 'alias-work'})['pages']
            run_one_fills = apply(run_one, 'fills', {'host': 'clean'})['rows']
        finally:
            run_one.close()

        # Run two, same host image but fresh budget: deliver the first
        # position, legally split the shared sibling, restart, then ask for
        # the remaining positions from a brand-new process.
        run_two = Archive(two_path)
        try:
            two_first = apply(run_two, 'step', {'host': 'clean', 'request': 'alias-work', 'event': 'two-first', 'count': 1})
            split = apply(run_two, 'split', dict(load('split-sibling.json'), host='clean'))
            after_split = apply(run_two, 'fills', {'host': 'clean'})['rows']
        finally:
            run_two.close()

        restarted = Archive(two_path)
        try:
            two_rest = apply(restarted, 'step', {'host': 'clean', 'request': 'alias-work', 'event': 'two-rest', 'count': 4})
            pages = apply(restarted, 'output', {'host': 'clean', 'request': 'alias-work'})['pages']
            fills = apply(restarted, 'fills', {'host': 'clean'})['rows']
            demand = apply(restarted, 'demand', {'host': 'clean', 'request': 'alias-work'})
            receipt = apply(restarted, 'receipt', {'host': 'clean', 'event': 'two-first'})
            outstanding = apply(restarted, 'outstanding', {'host': 'clean', 'request': 'alias-work'})
            cache = apply(restarted, 'cache', {'host': 'clean'})
        finally:
            restarted.close()

    return {'run_one': {'step': one, 'pages': run_one_pages, 'fills': run_one_fills},
            'run_two': {'first': two_first, 'split': split, 'fills_after_split': after_split,
                        'restarted_step': two_rest, 'pages': pages, 'fills': fills,
                        'demand': demand, 'receipt': receipt, 'outstanding': outstanding,
                        'cache': cache}}


def main(argv):
    command = argv[0] if argv else 'production'
    if command == 'production':
        return production()
    if command == 'alias':
        return alias()
    raise Rejected('unknown-scenario', scenario=command)
