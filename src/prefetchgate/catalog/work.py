"""Request population and immutable enrollment of its head-order inputs."""
from collections import Counter

from ..wire import Rejected, digest, lookup
from .contracts import requirement


def empty(registration):
    return {'schema': registration, 'requests': {}, 'rows': {}, 'arrivals': {}, 'frozen': None}


def enrolled(state, run):
    return lookup(state['catalog'], run, 'run')


def modify(group):
    if group['frozen'] is not None:
        raise Rejected('calibration-frozen', seal=group['frozen'])


def admit(group, forms):
    gathered = group['requests'].copy()
    changed = []
    for entry in forms:
        spec = requirement(entry, group['schema'])
        key = spec['request']
        if key in gathered:
            if spec != gathered[key]:
                raise Rejected('request-plan-conflict', request=key)
        else:
            gathered[key] = spec
            changed.append(key)
    if changed:
        modify(group)
        group['requests'] = gathered
    return sorted(changed)


def seal_of(group):
    source = {key: group[key] for key in ('schema', 'requests', 'rows')}
    return digest(source)


def by_profile(group, selected):
    return sorted((value for value in group['requests'].values()
                   if selected is None or selected == value['profile']), key=lambda value: value['request'])


def breakdown(group):
    count = Counter(entry['profile'] for entry in group['requests'].values())
    return {profile: count[profile] for profile in group['schema']['profiles']}


def orders(group, chosen):
    description = lookup(group['requests'], chosen, 'request')
    physical_candidates = {logical for order in description['heads'].values() for logical in order}
    return {'request': chosen, 'profiles': description['profile'], 'demand': description['demand'],
            'candidate_pages': sorted(physical_candidates), 'lengths': {head: len(values)
                          for head, values in description['heads'].items()}}


def index_pages(group, profile):
    pages = {}
    for request in by_profile(group, profile):
        for head, order in request['heads'].items():
            for position, logical in enumerate(order):
                slot = {'request': request['request'], 'head': head, 'position': position,
                        'first_demand': logical == request['demand']}
                pages.setdefault(logical, []).append(slot)
    return dict(sorted(pages.items()))


def check_sources(group):
    recorded = set()
    for part in group['arrivals'].values():
        keys = set(part['ids'])
        if not keys <= group['rows'].keys():
            raise Rejected('calibration-shard-incomplete', shard=part['shard'])
        recorded.update(keys)
    if recorded != group['rows'].keys():
        raise Rejected('calibration-source-incomplete')


def demand_coverage(group, profile):
    known = {}
    for work in by_profile(group, profile):
        request = work['request']
        positions = {}
        for head, order in work['heads'].items():
            if work['demand'] in order:
                positions[head] = order.index(work['demand'])
        without_demand = sorted(work['heads'].keys() - positions.keys())
        known[request] = {'profile': work['profile'], 'first': work['demand'], 'positions': positions,
                          'heads_without_demand': without_demand}
    return known


def required_pages(group):
    return sorted({logical for spec in group['requests'].values() for logical in
                   [spec['demand'], *(page for order in spec['heads'].values() for page in order)]})
