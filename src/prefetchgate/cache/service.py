"""Serve live resident pages and use actual transfers when called by the worker."""
from ..policies.service import view as policy_view
from ..topology.service import coordinate, host_key, station
from ..wire import Rejected
from .contracts import fill_args, origin_args, page_args, reasons_args, residency_args, warm_args
from .pages import assembly_stats, capacity, filled_bytes, find_origin, head_room, history, hit, page_entry, profile, transfer, transfer_totals, validate_resident, warm_rules


def warm(state, body):
    label, rule = warm_args(body)
    host = station(state, label)
    plan = policy_view(state, {'rule': rule})
    return {'host': label, 'rule': rule, **warm_rules(host, plan)}


def status(state, body):
    label = host_key(body)
    return {'host': label, **profile(station(state, label))}


def page(state, body):
    label, physical = page_args(body)
    host = station(state, label)
    return {'host': label, 'entry': page_entry(host, physical)}


def fills(state, body):
    label, start, count = fill_args(body)
    return {'host': label, **history(station(state, label), start, count)}


def prefetch(host, logical, reason):
    selected = coordinate(host, logical)
    physical = selected['physical']
    entry = transfer(host, physical, reason)
    if entry is None:
        return {'state': 'hold', 'basis': selected, 'remaining': capacity(host)}
    shared = entry.pop('shared', False)
    return {'state': 'ready', 'basis': selected, 'hex': entry['hex'], 'fill': not shared,
            'shared': shared, 'dma': entry['dma'], 'remaining': capacity(host)}


def demand_probe(host, logical):
    selected = coordinate(host, logical)
    if not hit(host, selected['physical']):
        return {'state': 'miss', 'basis': selected, 'hex': None}
    entry = validate_resident(host, selected['physical'])
    return {'state': 'hit', 'basis': selected, 'hex': entry['hex'], 'dma': entry['dma']}


def delivered_probe(host, work, logical):
    """A demand read of a name the request already delivered keeps those bytes."""
    for row in work['timeline']:
        if row['basis']['logical'] == logical:
            return {'state': 'hit', 'basis': row['basis'], 'hex': row['hex'], 'dma': row['dma']}
    return demand_probe(host, logical)


def require_loaded(host, plan):
    if host['session'] != plan['signature'] or plan['head'] not in host['loaded']:
        raise Rejected('rule-not-loaded', rule=plan['rule'])


def traced_dma(state, body):
    label, sequence = origin_args(body)
    host = station(state, label)
    return {'host': label, 'entry': find_origin(host, sequence)}


def dma_cost(state, body):
    label, reason = reasons_args(body)
    host = station(state, label)
    return {'host': label, 'reason': reason, 'remaining': capacity(host), 'groups': transfer_totals(host, reason)}


def residency(state, body):
    label, names = residency_args(body)
    host = station(state, label)
    available = [demand_probe(host, name) for name in names]
    return {'host': label, 'revision': host['revision'], 'residency': available,
            'hits': sum(item['state'] == 'hit' for item in available),
            'logical_count': len(available)}


def physical_output(state, body):
    label = host_key(body)
    host = station(state, label)
    return {'host': label, 'pages': filled_bytes(host), 'by_revision': assembly_stats(host)}


def head_capacity(state, body):
    label = host_key(body)
    host = station(state, label)
    return {'host': label, **head_room(host)}
