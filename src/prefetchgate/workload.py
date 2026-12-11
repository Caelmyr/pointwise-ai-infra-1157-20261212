"""Runnable normal path, weighted-fit benchmark, and shard-shape checks."""
from random import Random
from statistics import quantiles
from time import perf_counter
import tracemalloc

from .archive import Archive
from .routes import apply
from .wire import Rejected


def routine_rows(count):
    return [dict(id=f's{index}', profile='normal', weight=1 + index % 3, actual=index // 2,
                 scores={'repair': index // 3, 'main': index}) for index in range(count)]


def scenario(archive, parts):
    def call(action, **body):
        return apply(archive, action, body)
    run = 'routine'
    call('open', run=run, heads=['repair', 'main'], profiles=['normal'])
    description = {'request': 'first', 'profile': 'normal',
                   'heads': {'repair': ['later'], 'main': ['first']}, 'demand': 'first'}
    call('schedule', run=run, requests=[description])
    for key, rows in parts:
        call('ingest', run=run, shard=key, rows=rows)
    call('seal', run=run)
    return call('fit', run=run, min_support=1, min_bps=5000)


def demo():
    archive = Archive(':memory:')
    try:
        fit = scenario(archive, [('one', routine_rows(8))])
        def call(action, **body):
            return apply(archive, action, body)
        rule = call('commission', run='routine', card=fit['card'], rule='day', policy='static')
        call('host', host='device', backing={'x': '0102', 'y': 'ff'}, mapping={'first': 'x', 'later': 'y'},
             fill_budget=1, rule_slots=1)
        status = call('warm', host='device', rule='day')
        call('begin', host='device', rule='day', request='first')
        fetched = call('step', host='device', request='first', event='read', count=1)
        return {'fit': fit, 'rule': rule, 'loaded': status, 'prefetch': fetched,
                'first_demand': call('demand', host='device', request='first')}
    finally:
        archive.close()


def benchmark(count, repetitions):
    if not 3 <= count <= 50000 or not 2 <= repetitions <= 20:
        raise Rejected('bench-range')
    rows = routine_rows(count)
    deltas = []
    memory = 0
    for _ in range(repetitions):
        workspace = Archive(':memory:')
        try:
            tracemalloc.start()
            start = perf_counter()
            scenario(workspace, [('single', rows)])
            deltas.append(perf_counter() - start)
            memory = max(memory, tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
            workspace.close()
    return {'rows': count, 'runs': repetitions, 'p95_ms': round(quantiles(deltas, n=20, method='inclusive')[-1]*1000, 3),
            'rows_per_second': round(count * repetitions / sum(deltas)), 'peak_bytes': memory}


def fuzz(seed, rounds):
    if not 1 <= rounds <= 10000:
        raise Rejected('fuzz-range')
    random = Random(seed)
    for trial in range(rounds):
        rows = routine_rows(random.randint(3, 65))
        perturbed = rows + [random.choice(rows) for _ in range(6)]
        random.shuffle(perturbed)
        first, second = Archive(':memory:'), Archive(':memory:')
        try:
            left = scenario(first, [('direct', rows)])
            right = scenario(second, [('direct', perturbed)])
            if left != right:
                return {'seed': seed, 'rounds': rounds, 'mismatch': trial}
        finally:
            first.close()
            second.close()
    return {'seed': seed, 'rounds': rounds, 'mismatch': None}
