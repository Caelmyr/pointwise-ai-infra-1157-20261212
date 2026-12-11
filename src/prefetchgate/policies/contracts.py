"""A route may carry one head for everyone or one head per profile."""
from ..wire import Rejected, name, shape

POLICIES = {'static', 'per-profile', 'adaptive'}


def fitted(body):
    shape(body, ['run', 'card', 'rule'], ['policy'])
    policy = name(body.get('policy', 'adaptive'), 'policy')
    if policy not in POLICIES:
        raise Rejected('unknown-policy', policy=policy)
    return name(body['run'], 'run'), name(body['card'], 'card'), name(body['rule'], 'rule'), policy


def manual(body):
    shape(body, ['run', 'rule', 'selection'])
    return name(body['run'], 'run'), name(body['rule'], 'rule'), body['selection']


def key(body):
    shape(body, ['rule'])
    return name(body['rule'], 'rule')


def validate_selection(mapping, schema):
    shape(mapping, schema['profiles'])
    for profile, raw in mapping.items():
        head = name(raw, 'head')
        if head not in schema['heads']:
            raise Rejected('unknown-head', head=head, profile=profile)
    return dict(sorted(mapping.items()))
