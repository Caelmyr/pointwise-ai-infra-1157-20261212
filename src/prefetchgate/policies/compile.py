"""Turn rank-calibration evidence into deployable head IDs."""
from ..pairfit.service import rank, threshold
from ..wire import Rejected, digest, lookup


def qualified(metrics, limits):
    return [(head, detail) for head, detail in metrics.items() if threshold(detail, limits)]


def choose_static(card):
    """One head for every profile: best pooled agreement among eligible heads."""
    eligible = [(head, detail) for head, detail in card['total'].items() if detail['all_eligible']]
    if not eligible:
        raise Rejected('no-static-head')
    return rank(eligible)[0][0]


def choose_per_profile(card):
    selected = {}
    unsupported = []
    for profile, metrics in sorted(card['profile_metrics'].items()):
        eligible = qualified(metrics, card['limits'])
        if eligible:
            selected[profile] = rank(eligible)[0][0]
        else:
            unsupported.append(profile)
    if unsupported:
        raise Rejected('no-profile-head', profiles=unsupported)
    return selected


def select(card, policy):
    """Resolve a signing strategy.

    ``static``        -- one head, highest pooled agreement, eligible everywhere.
    ``per-profile``   -- best eligible head inside each profile (may stamp
                         several rule pages).
    ``adaptive``      -- the normal admission default: collapse to a single
                         qualifying head when one serves every profile (saving
                         rule pages), otherwise take the per-profile optimum.
    """
    if policy == 'static':
        head = choose_static(card)
        return {profile: head for profile in card['profile_metrics']}
    best = choose_per_profile(card)
    if policy == 'per-profile':
        return best
    if len(set(best.values())) == 1:
        return best
    try:
        head = choose_static(card)
    except Rejected:
        return best
    return {profile: head for profile in card['profile_metrics']}


def evidence(card, selection):
    """Per-profile comparable support, score and eligibility for each pick."""
    limits = card['limits']
    rows = {}
    for profile, head in sorted(selection.items()):
        detail = card['profile_metrics'][profile][head]
        rows[profile] = {'head': head, 'comparable': detail['comparable'],
                         'support': detail.get('support', detail['comparable']),
                         'agreement': detail['agreement'], 'score': detail.get('score', detail['agreement']),
                         'eligible': threshold(detail, limits)}
    pooled = {}
    for head in sorted(set(selection.values())):
        detail = card['total'][head]
        pooled[head] = {'comparable': detail['comparable'], 'agreement': detail['agreement'],
                        'score': detail.get('score', detail['agreement'])}
    return {'profiles': rows, 'pooled': pooled}


def rule_value(run, seal, label, card, policy, selection, evidence=None):
    assembled = {'rule': label, 'run': run, 'seal': seal, 'card': card, 'policy': policy,
                 'selection': selection, 'rule_pages': sorted(set(selection.values()))}
    if evidence is not None:
        assembled['evidence'] = evidence
    return {**assembled, 'signature': digest(assembled)}


def rule_ref(state, name):
    return lookup(state['rules'], name, 'rule')


def verify_rule(rule, group):
    if group['frozen'] != rule['seal']:
        raise Rejected('rule-seal-conflict', rule=rule['rule'])
    if digest({key: value for key, value in rule.items() if key != 'signature'}) != rule['signature']:
        raise Rejected('rule-checksum', rule=rule['rule'])
    return rule


def signed(state, value):
    name = value['rule']
    prior = state['rules'].get(name)
    if prior is not None and prior != value:
        raise Rejected('rule-conflict', rule=name)
    state['rules'][name] = value
    return value


def compatibility(rule, options):
    known = set(options)
    needed = set(rule['rule_pages'])
    overlap = sorted(known & needed)
    extras = sorted(needed - known)
    return {'already_loaded': overlap, 'need_loading': extras, 'rule_pages': len(needed)}


def compare_orders(group, left, right):
    results = []
    for request, job in sorted(group['requests'].items()):
        profile = job['profile']
        first, second = left['selection'][profile], right['selection'][profile]
        old_order, new_order = job['heads'][first], job['heads'][second]
        if old_order == new_order:
            continue
        results.append({'request': request, 'profile': profile, 'first_head': first, 'second_head': second,
                        'first_top': old_order[0], 'second_top': new_order[0], 'first_demand': job['demand']})
    return results


def rules_for(state, run, seal):
    values = []
    for key, rule in sorted(state['rules'].items()):
        if rule['run'] == run and rule['seal'] == seal:
            values.append({'rule': key, 'card': rule['card'], 'policy': rule['policy'],
                           'selection': rule['selection'], 'signature': rule['signature']})
    return values


def requests_for(group, rule, head):
    selected = []
    profiles = {profile for profile, assigned in rule['selection'].items() if assigned == head}
    for request in group['requests'].values():
        if request['profile'] in profiles:
            ordering = request['heads'][head]
            selected.append({'request': request['request'], 'profile': request['profile'],
                             'head': head, 'top': ordering[0], 'demand': request['demand']})
    return sorted(selected, key=lambda item: item['request'])
