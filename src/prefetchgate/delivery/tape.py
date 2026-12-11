"""Write one prefetch outcome per actually served position."""
from ..wire import Rejected, lookup


def prefetch(host, logical, reason):
    from ..cache.service import prefetch as load_page

    return load_page(host, logical, reason)


def schedule(host, order):
    request = order['request']
    previous = host['requests'].get(request)
    if previous is not None:
        if previous['basis'] != order:
            raise Rejected('work-conflict', request=request)
        return previous
    work = {'basis': order, 'cursor': 0, 'timeline': [], 'demand': None}
    host['requests'][request] = work
    return work


def get(host, key):
    return lookup(host['requests'], key, 'work')


def advance(host, work, steps):
    from ..cache.service import capacity

    basis = work['basis']
    before = work['cursor']
    finish = min(before + steps, len(basis['order']))
    attempted = None
    rows = []
    for pos in range(before, finish):
        logical = basis['order'][pos]
        outcome = prefetch(host, logical, basis['request'])
        event = {'position': pos, **outcome}
        if event['state'] == 'hold':
            attempted = event
            break
        rows.append(event)
    work['cursor'] += len(rows)
    work['timeline'].extend(rows)
    return {'request': basis['request'], 'start': before, 'cursor': work['cursor'],
            'sent': rows, 'held': attempted, 'remaining': capacity(host),
            'complete': work['cursor'] == len(basis['order'])}


def first_demand(host, work):
    from ..cache.service import delivered_probe

    if work['demand'] is None:
        basis = work['basis']
        read = delivered_probe(host, work, basis['demand'])
        work['demand'] = {'request': basis['request'], 'head': basis['head'], **read}
    return work['demand']


def retrieve(host, operation, args):
    prior = host['events'].get(operation)
    if prior is None:
        return None
    if prior['intent'] != args:
        raise Rejected('step-conflict', event=operation)
    return prior['response']


def work_status(work):
    return {'basis': work['basis'], 'cursor': work['cursor'], 'length': len(work['basis']['order']),
            'demand': work['demand'], 'complete': work['cursor'] == len(work['basis']['order'])}


def material(work):
    delivered = []
    for index, row in enumerate(work['timeline']):
        basis = row['basis']
        expected = work['basis']['order'][index]
        if row['position'] != index or basis['logical'] != expected:
            raise Rejected('receipt-coordinate-conflict', logical=expected)
        payload = bytes.fromhex(row['hex'])
        delivered.append({'position': index, 'logical': expected, 'physical': basis['physical'],
                          'map_revision': basis['revision'], 'hex': row['hex'], 'bytes': len(payload)})
    return delivered


def usage(work):
    rows = material(work)
    by_uid = {}
    for row in rows:
        stats = by_uid.setdefault(row['physical'], {'positions': [], 'map_revisions': set()})
        stats['positions'].append(row['position'])
        stats['map_revisions'].add(row['map_revision'])
    return {uid: {'positions': entry['positions'], 'map_revisions': sorted(entry['map_revisions'])}
            for uid, entry in sorted(by_uid.items())}


def issued(host, key):
    received = [entry['response'] for entry in host['events'].values() if entry['intent']['request'] == key]
    return sorted(received, key=lambda row: (row['start'], row['event']))


def outstanding(work):
    order = work['basis']['order']
    first = work['cursor']
    return [{'position': index, 'logical': order[index]} for index in range(first, len(order))]


def page_receipt(work, position):
    if position >= work['cursor']:
        raise Rejected('page-not-delivered', position=position, cursor=work['cursor'])
    return work['timeline'][position]
