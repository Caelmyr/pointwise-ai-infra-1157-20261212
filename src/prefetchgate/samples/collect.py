"""Deduplicate scored identities and expose what can actually count in a fit."""
from collections import Counter

from ..wire import Rejected, digest, lookup
from .contracts import sample


def identify(raw, schema):
    canonical = {}
    for incoming in raw:
        row = sample(incoming, schema)
        key = row['id']
        if key in canonical and canonical[key] != row:
            raise Rejected('shard-row-conflict', id=key)
        canonical[key] = row
    return canonical


def merged(before, found):
    combined = before.copy()
    for key, row in found.items():
        existing = combined.setdefault(key, row)
        if existing != row:
            raise Rejected('sample-conflict', id=key)
    return combined


def admissible(row):
    return not row['masked'] and row['weight'] > 0


def population(group, selected):
    return sorted((row for row in group['rows'].values() if selected is None or row['profile'] == selected),
                  key=lambda row: row['id'])


def telemetry(rows):
    results = {}
    distinct = {}
    for row in rows:
        profile = row['profile']
        counters = results.setdefault(profile, Counter())
        counters['observed'] += 1
        counters['masked'] += row['masked']
        counters['zero_weight'] += row['weight'] == 0
        if admissible(row):
            counters['supported'] += 1
            counters['weight'] += row['weight']
            distinct.setdefault(profile, set()).add(row['actual'])
    return {key: {'observed': counts['observed'], 'masked': counts['masked'], 'zero_weight': counts['zero_weight'],
                  'supported': counts['supported'], 'weight': counts['weight'],
                  'levels': len(distinct.get(key, ()))} for key, counts in sorted(results.items())}


def source_shards(group, identity):
    return sorted(name for name, history in group['arrivals'].items() if identity in history['ids'])


def manifest(rows):
    order = sorted(rows)
    return {'ids': order, 'hash': digest(rows), 'rows': len(order),
            'valid_weight': sum(row['weight'] for row in rows.values() if admissible(row))}


def support_by_benefit(rows):
    levels = {}
    for row in rows:
        if not admissible(row):
            continue
        benefit = row['actual']
        cell = levels.setdefault(benefit, {'weight': 0, 'identities': [], 'distinct': 0})
        cell['weight'] += row['weight']
        cell['identities'].append(row['id'])
        cell['distinct'] += 1
    return [{'actual': level, **levels[level]} for level in sorted(levels)]


def support_by_score(rows, head):
    weighted = {}
    for row in rows:
        value = row['scores'][head]
        entry = weighted.setdefault(value, {'present': 0, 'weight': 0, 'excluded': 0})
        entry['present'] += 1
        if admissible(row):
            entry['weight'] += row['weight']
        else:
            entry['excluded'] += 1
    return [{'score': value, **weighted[value]} for value in sorted(weighted)]


def shard_overlap(group, name_a, name_b):
    left = set(lookup(group['arrivals'], name_a, 'shard')['ids'])
    right = set(lookup(group['arrivals'], name_b, 'shard')['ids'])
    return {'common': sorted(left & right), 'first_only': sorted(left - right),
            'second_only': sorted(right - left)}
