"""Physical page UIDs are immutable; logical page mappings are revisioned."""
from ..wire import Rejected, name, number, shape, unique_names


def page(value):
    if not isinstance(value, str) or not 0 < len(value) <= 16384 or len(value) % 2:
        raise Rejected('invalid-page-bytes')
    if any(char not in '0123456789abcdefABCDEF' for char in value):
        raise Rejected('invalid-page-bytes')
    return value.lower()


def config(body):
    shape(body, ['host', 'backing', 'mapping', 'fill_budget', 'rule_slots'])
    physical = body['backing']
    logical = body['mapping']
    shape(physical, (), physical if isinstance(physical, dict) else ())
    shape(logical, (), logical if isinstance(logical, dict) else ())
    if not physical or not logical:
        raise Rejected('empty-mapping')
    backing = {name(ref, 'physical'): page(raw) for ref, raw in sorted(physical.items())}
    mapping = {name(key, 'logical'): name(value, 'physical') for key, value in sorted(logical.items())}
    for ref in mapping.values():
        if ref not in backing:
            raise Rejected('unknown-physical', id=ref)
    return {'host': name(body['host'], 'host'), 'mapping': mapping, 'backing': backing,
            'fill_budget': number(body['fill_budget'], 'fill_budget', maximum=50000),
            'rule_slots': number(body['rule_slots'], 'rule_slots', 1, 12)}


def host_key(body):
    shape(body, ['host'])
    return name(body['host'], 'host')


def mapping_request(body):
    shape(body, ['host', 'logical'])
    return name(body['host'], 'host'), name(body['logical'], 'logical')


def split_request(body):
    shape(body, ['host', 'expected', 'event', 'logical', 'physical', 'hex'])
    return {'host': name(body['host'], 'host'), 'expected': number(body['expected'], 'expected', 1),
            'event': name(body['event'], 'event'), 'logical': name(body['logical'], 'logical'),
            'physical': name(body['physical'], 'physical'), 'hex': page(body['hex'])}


def revision_query(body):
    shape(body, ['host', 'revision'])
    return name(body['host'], 'host'), number(body['revision'], 'revision', 1)


def resolution_batch(body):
    shape(body, ['host', 'logical'])
    return name(body['host'], 'host'), unique_names(body['logical'], 'logical')
