"""Build and inspect sealed numeric calibrations before selecting worker policy."""
from fractions import Fraction

from ..catalog.service import enrolled
from ..wire import Rejected, digest, lookup, name, shape
from .contracts import Tally, fit_request, read_key, support_gap, threshold
from .votes import shard_votes


def fit(state, body):
    limits = fit_request(body)
    group = enrolled(state, limits['run'])
    seal = group['frozen']
    if seal is None:
        raise Rejected('calibration-not-sealed')
    votes = shard_votes(group)
    profiles = {profile: {head: vote.view() for head, vote in headings.items()}
                for profile, headings in votes.items()}
    overall = {}
    for head in group['schema']['heads']:
        metric = sum((headings[head] for headings in votes.values()), Tally()).view()
        overall[head] = {**metric, 'all_eligible': all(threshold(metrics[head], limits) for metrics in profiles.values())}
    card = {'run': limits['run'], 'seal': seal, 'limits': limits, 'profile_metrics': profiles, 'total': overall}
    ref = digest(card)
    state['fits'].setdefault(limits['run'], {})[ref] = {**card, 'card': ref}
    return state['fits'][limits['run']][ref]


def card_for(state, run, key):
    return lookup(state['fits'].get(run, {}), key, 'fit')


def read_fit(state, body):
    run, key = read_key(body)
    return card_for(state, run, key)


def rank(values):
    return sorted(values, key=lambda item: (-Fraction(*(item[1]['agreement'] or [0, 1])), item[0]))


def inspect_fit(state, body):
    shape(body, ['run', 'card'], ['profile'])
    run = name(body['run'], 'run')
    card = card_for(state, run, name(body['card'], 'card'))
    profile = name(body['profile'], 'profile') if 'profile' in body else None
    scores = card['total'] if profile is None else lookup(card['profile_metrics'], profile, 'profile')
    rankable = {head: value for head, value in scores.items() if value['comparable']}
    ordered = [{'head': head, **metric} for head, metric in rank(rankable.items())]
    return {'run': run, 'card': card['card'], 'profile': profile, 'ranked': ordered,
            'unsupported': sorted(scores.keys() - rankable.keys())}


def gates(state, body):
    run, identity = read_key(body)
    card = card_for(state, run, identity)
    limits = card['limits']
    results = {profile: {head: support_gap(metric, limits) for head, metric in heads.items()}
               for profile, heads in card['profile_metrics'].items()}
    return {'run': run, 'card': identity, 'seal': card['seal'], 'profiles': results}


def fitting_history(state, body):
    shape(body, ['run'])
    run = name(body['run'], 'run')
    group = enrolled(state, run)
    values = [{'card': key, 'seal': item['seal'], 'limits': item['limits']}
              for key, item in sorted(state['fits'].get(run, {}).items())]
    return {'run': run, 'seal': group['frozen'], 'cards': values}


def support_table(state, body):
    run, identity = read_key(body)
    card = card_for(state, run, identity)
    values = {profile: {head: metric['comparable'] for head, metric in heads.items()}
              for profile, heads in card['profile_metrics'].items()}
    return {'card': identity, 'seal': card['seal'], 'profiles': values}
