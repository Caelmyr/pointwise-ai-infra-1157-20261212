"""Provision and inspect the worker's memory map independently of model ranking."""
from ..wire import Rejected, name, number, shape
from .contracts import config, host_key, mapping_request, resolution_batch, revision_query, split_request
from .mapbook import changed_between, coordinate, layout, make, move, physical_inventory, snapshots, split_feed, station


def provision(state, body):
    configuration = config(body)
    name = configuration['host']
    host = state['hosts'].get(name)
    if host is None:
        host = make(configuration)
        state['hosts'][name] = host
    elif host['configuration'] != configuration:
        raise Rejected('host-configuration-conflict', host=name)
    return {**layout(host), 'fill_budget': configuration['fill_budget'], 'rule_slots': configuration['rule_slots']}


def map_view(state, body):
    return layout(station(state, host_key(body)))


def resolve(state, body):
    name, logical = mapping_request(body)
    host = station(state, name)
    return {'host': name, **coordinate(host, logical)}


def split(state, body):
    proposed = split_request(body)
    return move(station(state, proposed['host']), proposed)


def moves(state, body):
    name = host_key(body)
    host = station(state, name)
    events = sorted((event['result'] for event in host['moves'].values()), key=lambda event: event['revision'])
    return {'host': name, 'revision': host['revision'], 'events': events}


def map_history(state, body):
    key, revision = revision_query(body)
    return snapshots(station(state, key), revision)


def physical_pages(state, body):
    key = host_key(body)
    host = station(state, key)
    pages = physical_inventory(host)
    return {'host': key, 'revision': host['revision'], 'physical': pages,
            'backing_bytes': sum(item['byte_count'] for item in pages.values())}


def resolve_batch(state, body):
    key, logical = resolution_batch(body)
    host = station(state, key)
    values = [coordinate(host, identity) for identity in logical]
    return {'host': key, 'revision': host['revision'], 'identities': values,
            'physical_count': len({item['physical'] for item in values})}


def lineage(state, body):
    key, logical = mapping_request(body)
    return {'host': key, **split_feed(station(state, key), logical)}


def compare_history(state, body):
    shape(body, ['host', 'from', 'to'])
    key = name(body['host'], 'host')
    first = number(body['from'], 'from', 1)
    last = number(body['to'], 'to', 1)
    return {'host': key, **changed_between(station(state, key), first, last)}
