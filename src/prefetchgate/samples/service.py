"""Store calibration telemetry with exact part and entity replay tracking."""
from ..catalog.service import enrolled, modify
from ..wire import Rejected, lookup
from .collect import admissible, identify, manifest, merged, population, source_shards, shard_overlap, support_by_benefit, support_by_score, telemetry
from .contracts import by_row, hist_query, overlap_query, profile_query, replay_key, shard


def ingest(state, body):
    run, part, raw = shard(body)
    group = enrolled(state, run)
    canonical = identify(raw, group['schema'])
    receipt = manifest(canonical)
    prior = group['arrivals'].get(part)
    if prior is not None:
        if prior['hash'] != receipt['hash']:
            raise Rejected('shard-replay-conflict', shard=part)
        return prior
    modify(group)
    combined = merged(group['rows'], canonical)
    receipt.update(run=run, shard=part, accepted=len(combined) - len(group['rows']))
    receipt['already_known'] = len(canonical) - receipt['accepted']
    group['arrivals'][part] = receipt
    group['rows'] = combined
    return receipt


def sample_view(state, body):
    run, identity = by_row(body)
    group = enrolled(state, run)
    value = lookup(group['rows'], identity, 'sample')
    return {'run': run, 'row': value, 'eligible': admissible(value), 'shards': source_shards(group, identity)}


def shard_view(state, body):
    run, part = replay_key(body)
    return lookup(enrolled(state, run)['arrivals'], part, 'shard')


def inventory(state, body):
    run, scope = profile_query(body)
    group = enrolled(state, run)
    facts = population(group, scope)
    included = sum(admissible(row) for row in facts)
    return {'run': run, 'scope': scope, 'seal': group['frozen'], 'stats': telemetry(facts), 'facts': facts,
            'included': included, 'excluded': len(facts) - included}


def shard_inventory(state, body):
    run, scope = profile_query(body)
    group = enrolled(state, run)
    ids = {row['id'] for row in population(group, scope)}
    members = {key: sorted(ids.intersection(mark['ids'])) for key, mark in sorted(group['arrivals'].items())}
    return {'run': run, 'scope': scope, 'parts': members,
            'distinct_rows': len(ids), 'recorded_rows': sum(map(len, members.values()))}


def histograms(state, body):
    run, profile, head = hist_query(body)
    group = enrolled(state, run)
    if profile not in group['schema']['profiles'] or head not in group['schema']['heads']:
        raise Rejected('histogram-outside-catalog')
    rows = population(group, profile)
    return {'run': run, 'profile': profile, 'head': head, 'seal': group['frozen'],
            'records': len(rows), 'actual': support_by_benefit(rows),
            'scores': support_by_score(rows, head)}


def overlap(state, body):
    run, left, right = overlap_query(body)
    return {'run': run, 'first': left, 'second': right, **shard_overlap(enrolled(state, run), left, right)}
