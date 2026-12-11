"""Open current backing and record a copy-on-write separation at physical handoff."""
from ..wire import Rejected, digest, lookup


def make(configuration):
    return {'configuration': configuration, 'revision': 1, 'backing': configuration['backing'].copy(),
            'images': configuration['backing'].copy(), 'mapping': configuration['mapping'].copy(),
            'moves': {}, 'ready': {}, 'fills': [], 'loaded': [], 'session': None,
            'requests': {}, 'events': {}}


def station(state, identity):
    return lookup(state['hosts'], identity, 'host')


def coordinate(host, logical):
    uid = lookup(host['mapping'], logical, 'logical')
    return {'logical': logical, 'physical': uid, 'revision': host['revision']}


def snapshot(host, physical):
    """Bytes this physical UID holds at the current map revision.

    A split freezes the shared page's old image under the original UID so the
    new physical identity can never inherit edits made after the split.
    """
    return lookup(host['images'], physical, 'physical')


def move(host, change):
    operation = change['event']
    fingerprint = digest(change)
    old_move = host['moves'].get(operation)
    if old_move is not None:
        if old_move['intent'] != fingerprint:
            raise Rejected('split-conflict', event=operation)
        return old_move['result']
    if host['revision'] != change['expected']:
        raise Rejected('map-revision', actual=host['revision'])
    prior = coordinate(host, change['logical'])['physical']
    if sum(value == prior for value in host['mapping'].values()) < 2:
        raise Rejected('unshared-logical', logical=change['logical'])
    new = change['physical']
    if new in host['backing']:
        raise Rejected('physical-uid-already-used', physical=new)
    host['backing'][new] = change['hex']
    host['images'][new] = change['hex']
    host['mapping'][change['logical']] = new
    host['revision'] += 1
    record = {'event': operation, 'host': change['host'], 'revision': host['revision'],
              'logical': change['logical'], 'from': prior, 'to': new}
    host['moves'][operation] = {'intent': fingerprint, 'result': record}
    return record


def layout(host):
    by_physical = {}
    for logical, physical in sorted(host['mapping'].items()):
        by_physical.setdefault(physical, []).append(logical)
    return {'host': host['configuration']['host'], 'revision': host['revision'],
            'mapping': host['mapping'], 'aliases': dict(sorted(by_physical.items()))}


def snapshots(host, revision):
    if revision > host['revision']:
        raise Rejected('unknown-map-revision', actual=host['revision'])
    names = host['configuration']['mapping'].copy()
    events = sorted((entry['result'] for entry in host['moves'].values()), key=lambda row: row['revision'])
    for event in events:
        if event['revision'] > revision:
            break
        names[event['logical']] = event['to']
    return layout({'configuration': host['configuration'], 'revision': revision, 'mapping': names})


def physical_inventory(host):
    names = layout(host)['aliases']
    return {uid: {'byte_count': len(content) // 2, 'aliases': names.get(uid, []),
                  'resident': uid in host['ready']} for uid, content in sorted(host['backing'].items())}


def split_feed(host, logical):
    origin = host['configuration']['mapping'].get(logical)
    if origin is None:
        raise Rejected('unknown-logical', id=logical)
    target = host['mapping'][logical]
    identity_moves = [row['result'] for row in host['moves'].values() if row['result']['logical'] == logical]
    return {'logical': logical, 'initial': origin, 'current': target,
            'events': sorted(identity_moves, key=lambda step: step['revision'])}


def changed_between(host, older, newer):
    if older > newer:
        raise Rejected('map-revision-order')
    old = snapshots(host, older)['mapping']
    new = snapshots(host, newer)['mapping']
    shifts = {key: {'before': value, 'after': new[key]} for key, value in old.items() if value != new[key]}
    unchanged = sorted(old.keys() - shifts.keys())
    return {'from': older, 'to': newer, 'changes': shifts,
            'unchanged': unchanged, 'changed_count': len(shifts)}
