"""Telemetry rows capture priority and later-observed benefit for one identity."""
from ..wire import Rejected, items, name, number, shape


def sample(raw, configuration):
    shape(raw, ['id', 'profile', 'weight', 'actual', 'scores'], ['masked'])
    identity = name(raw['id'], 'id')
    profile = name(raw['profile'], 'profile')
    if profile not in configuration['profiles']:
        raise Rejected('profile-outside-catalog', profile=profile)
    masked = raw.get('masked', False)
    if type(masked) is not bool:
        raise Rejected('invalid-mask', id=identity)
    heads = configuration['heads']
    shape(raw['scores'], heads)
    scores = {head: number(raw['scores'][head], head, -10**12) for head in heads}
    return {'id': identity, 'profile': profile, 'weight': number(raw['weight'], 'weight', maximum=10**6),
            'actual': number(raw['actual'], 'actual', -10**12), 'scores': scores, 'masked': masked}


def shard(body):
    shape(body, ['run', 'shard', 'rows'])
    return name(body['run'], 'run'), name(body['shard'], 'shard'), items(body['rows'], 'rows')


def replay_key(body):
    shape(body, ['run', 'shard'])
    return name(body['run'], 'run'), name(body['shard'], 'shard')


def by_row(body):
    shape(body, ['run', 'id'])
    return name(body['run'], 'run'), name(body['id'], 'id')


def profile_query(body):
    shape(body, ['run'], ['profile'])
    return name(body['run'], 'run'), name(body['profile'], 'profile') if 'profile' in body else None


def hist_query(body):
    shape(body, ['run', 'profile', 'head'])
    return tuple(name(body[key], key) for key in ('run', 'profile', 'head'))


def overlap_query(body):
    shape(body, ['run', 'first', 'second'])
    return tuple(name(body[key], key) for key in ('run', 'first', 'second'))
