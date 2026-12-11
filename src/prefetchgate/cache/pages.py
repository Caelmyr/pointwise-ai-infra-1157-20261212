"""Model rule residency and deterministic DMA trace for actual cache operations."""
from ..topology.mapbook import snapshot
from ..wire import Rejected, lookup


def capacity(host):
    return host['configuration']['fill_budget'] - len(host['fills'])


def page_entry(host, physical):
    return lookup(host['ready'], physical, 'resident-page')


def hit(host, physical):
    return physical in host['ready']


def transfer(host, physical, reason):
    """Fill a physical page at most once for the whole host session.

    A resident page is already an exact copy of its immutable backing UID, so a
    second logical alias that resolves to the same page shares that transfer:
    no new DMA is attempted and no budget is debited.
    """
    if physical in host['ready']:
        return {'shared': True, **host['ready'][physical]}
    if capacity(host) <= 0:
        return None
    payload = snapshot(host, physical)
    entry = {'physical': physical, 'hex': payload, 'dma': len(host['fills']) + 1,
             'reason': reason, 'map_revision': host['revision']}
    host['fills'].append(entry)
    host['ready'][physical] = entry
    return entry


def warm_rules(host, rule):
    living = sorted(set(host['loaded']) | set(rule['rule_pages']))
    slots = host['configuration']['rule_slots']
    if len(living) > slots:
        raise Rejected('no-rule-slots', requested=len(living), slots=slots)
    new = [head for head in living if head not in host['loaded']]
    host['loaded'] = living
    previous = host['session']
    if previous is not None and previous != rule['signature']:
        raise Rejected('host-already-loaded')
    host['session'] = rule['signature']
    return {'loaded': new, 'resident_heads': living, 'slots': slots}


def profile(host):
    lengths = {row['physical']: len(row['hex']) // 2 for row in host['ready'].values()}
    return {'used_fills': len(host['fills']), 'remaining': capacity(host), 'loaded_heads': host['loaded'],
            'rule_slots': host['configuration']['rule_slots'], 'resident_pages': sorted(lengths),
            'resident_bytes': sum(lengths.values())}


def history(host, start, count):
    last = len(host['fills'])
    current = host['fills'][start:start + count]
    return {'used': last, 'rows': current, 'next': start + len(current) if start + len(current) < last else None}


def find_origin(host, sequence):
    if sequence > len(host['fills']):
        raise Rejected('unknown-dma', dma=sequence)
    event = host['fills'][sequence - 1]
    if event['dma'] != sequence:
        raise Rejected('dma-sequence-conflict', dma=sequence)
    return event


def transfer_totals(host, reason):
    counts = {}
    for event in host['fills']:
        source = event['reason']
        if reason is not None and source != reason:
            continue
        cell = counts.setdefault(source, {'fills': 0, 'bytes': 0, 'physical': set()})
        cell['fills'] += 1
        cell['bytes'] += len(event['hex']) // 2
        cell['physical'].add(event['physical'])
    return {key: {'fills': item['fills'], 'bytes': item['bytes'], 'physical': sorted(item['physical'])}
            for key, item in sorted(counts.items())}


def validate_resident(host, physical):
    latest = page_entry(host, physical)
    origin = find_origin(host, latest['dma'])
    image = snapshot(host, physical)
    if origin != latest or image != latest['hex']:
        raise Rejected('stale-cache-image', physical=physical)
    return latest


def assembly_stats(host):
    by_revision = {}
    for op in host['fills']:
        rev = str(op['map_revision'])
        values = by_revision.setdefault(rev, {'fills': 0, 'bytes': 0})
        values['fills'] += 1
        values['bytes'] += len(op['hex']) // 2
    return by_revision


def filled_bytes(host):
    verified = [validate_resident(host, uid) for uid in sorted(host['ready'])]
    return {row['physical']: {'hex': row['hex'], 'dma': row['dma'], 'source_revision': row['map_revision']}
            for row in verified}


def head_room(host):
    ceiling = host['configuration']['rule_slots']
    active = host['loaded']
    return {'remaining_slots': ceiling - len(active), 'session': host['session'], 'active': active,
            'slots': ceiling, 'loaded_count': len(active)}
