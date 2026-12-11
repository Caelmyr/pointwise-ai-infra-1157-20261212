"""Frozen serving requests and the pool of priority rules under test."""
from ..wire import Rejected, items, name, shape, unique_names


def run_id(body):
    shape(body, ['run'])
    return name(body['run'], 'run')


def opening(body):
    shape(body, ['run', 'heads', 'profiles'])
    heads = unique_names(body['heads'], 'heads')
    profiles = unique_names(body['profiles'], 'profiles')
    if not heads or not profiles:
        raise Rejected('empty-catalog')
    if len(heads) > 12 or len(profiles) > 12:
        raise Rejected('catalog-size')
    return {'run': name(body['run'], 'run'), 'heads': sorted(heads), 'profiles': sorted(profiles)}


def requirement(raw, configured):
    shape(raw, ['request', 'profile', 'heads', 'demand'])
    profile = name(raw['profile'], 'profile')
    if profile not in configured['profiles']:
        raise Rejected('profile-outside-catalog', profile=profile)
    heads = raw['heads']
    shape(heads, configured['heads'])
    ranked = {head: unique_names(queue, 'logical') for head, queue in sorted(heads.items())}
    if any(not values for values in ranked.values()):
        raise Rejected('empty-prefetch-order')
    return {'request': name(raw['request'], 'request'), 'profile': profile,
            'heads': ranked, 'demand': name(raw['demand'], 'demand')}


def intakes(body):
    shape(body, ['run', 'requests'])
    return name(body['run'], 'run'), items(body['requests'], 'requests')


def filter_requests(body):
    shape(body, ['run'], ['profile'])
    return name(body['run'], 'run'), name(body['profile'], 'profile') if 'profile' in body else None


def get_id(body):
    shape(body, ['run', 'request'])
    return name(body['run'], 'run'), name(body['request'], 'request')
