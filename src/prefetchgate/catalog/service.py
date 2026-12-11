"""CLI-adapted operations for deployment request facts."""
from ..wire import Rejected, lookup
from .contracts import filter_requests, get_id, intakes, opening, run_id
from .work import admit, breakdown, by_profile, check_sources, demand_coverage, empty, index_pages, enrolled, modify, orders, required_pages, seal_of


def open_run(state, body):
    schema = opening(body)
    run = schema['run']
    previous = state['catalog'].get(run)
    if previous is not None:
        if previous['schema'] != schema:
            raise Rejected('catalog-conflict', run=run)
    else:
        state['catalog'][run] = empty(schema)
    return schema


def schedule(state, body):
    run, requests = intakes(body)
    group = enrolled(state, run)
    added = admit(group, requests)
    return {'run': run, 'added': added, 'profiles': breakdown(group)}


def freeze(state, body):
    run = run_id(body)
    register = enrolled(state, run)
    if not register['rows'] or not register['requests']:
        raise Rejected('calibration-incomplete', run=run)
    if register['frozen'] is None:
        check_sources(register)
        register['frozen'] = seal_of(register)
    return {'run': run, 'seal': register['frozen'], 'profiles': breakdown(register),
            'samples': len(register['rows']), 'logical_pages': required_pages(register)}


def inspect(state, body):
    run, profile = filter_requests(body)
    group = enrolled(state, run)
    if profile is not None and profile not in group['schema']['profiles']:
        raise Rejected('profile-outside-catalog', profile=profile)
    return {'schema': group['schema'], 'requests': by_profile(group, profile), 'seal': group['frozen']}


def request(state, body):
    run, selected = get_id(body)
    group = enrolled(state, run)
    entry = lookup(group['requests'], selected, 'request')
    return {'run': run, 'seal': group['frozen'], 'work': entry, 'summary': orders(group, selected)}


def status(state, body):
    run = run_id(body)
    group = enrolled(state, run)
    return {'run': run, 'profiles': breakdown(group), 'sample_count': len(group['rows']),
            'shards': len(group['arrivals']), 'frozen': group['frozen']}


def page_index(state, body):
    run, scope = filter_requests(body)
    group = enrolled(state, run)
    return {'run': run, 'seal': group['frozen'], 'profile': scope, 'logical': index_pages(group, scope)}


def coverage(state, body):
    run, scope = filter_requests(body)
    group = enrolled(state, run)
    return {'run': run, 'profile': scope, 'demand': demand_coverage(group, scope)}
