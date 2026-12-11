"""Sign a frozen priority plan and expose the orders that serving will follow."""
from ..catalog.service import enrolled
from ..pairfit.service import card_for
from ..wire import Rejected, lookup, name, number, shape, unique_names
from .compile import compare_orders, compatibility, evidence, rule_ref, requests_for, rule_value, rules_for, select, signed, verify_rule
from .contracts import fitted, key, manual, validate_selection


def commission(state, body):
    run, card, label, strategy = fitted(body)
    group = enrolled(state, run)
    source = card_for(state, run, card)
    if source['seal'] != group['frozen']:
        raise Rejected('training-source-stale')
    chosen = select(source, strategy)
    return signed(state, rule_value(run, source['seal'], label, card, strategy, chosen,
                                    evidence(source, chosen)))


def deploy(state, body):
    """Normal production admission without a caller-supplied ``policy``.

    Signs the card with the built-in ``adaptive`` commitment: keep one head
    that qualifies on every profile it serves when that is possible (a single
    rule page), otherwise take the per-profile optimum (may occupy several
    rule pages).  Existing ``static``/``per-profile``/``manual`` stay intact.
    """
    shape(body, ['run', 'card', 'rule'])
    run = name(body['run'], 'run')
    card = name(body['card'], 'card')
    label = name(body['rule'], 'rule')
    group = enrolled(state, run)
    source = card_for(state, run, card)
    if source['seal'] != group['frozen']:
        raise Rejected('training-source-stale')
    chosen = select(source, 'adaptive')
    return signed(state, rule_value(run, source['seal'], label, card, 'adaptive', chosen,
                                    evidence(source, chosen)))


def commission_manual(state, body):
    run, label, raw = manual(body)
    group = enrolled(state, run)
    if group['frozen'] is None:
        raise Rejected('calibration-not-sealed')
    selection = validate_selection(raw, group['schema'])
    return signed(state, rule_value(run, group['frozen'], label, None, 'manual', selection))


def view(state, body):
    rule = rule_ref(state, key(body))
    return verify_rule(rule, enrolled(state, rule['run']))


def serve_order(state, rule_id, request):
    rule = view(state, {'rule': rule_id})
    group = enrolled(state, rule['run'])
    work = lookup(group['requests'], request, 'request')
    head = rule['selection'][work['profile']]
    return {'run': rule['run'], 'rule': rule_id, 'signature': rule['signature'],
            'request': request, 'profile': work['profile'], 'head': head,
            'order': work['heads'][head], 'demand': work['demand']}


def preview(state, body):
    shape(body, ['rule', 'request'])
    return serve_order(state, name(body['rule'], 'rule'), name(body['request'], 'request'))


def impact(state, body):
    rule = view(state, body)
    group = enrolled(state, rule['run'])
    heads = {head: [] for head in rule['rule_pages']}
    for key, request in sorted(group['requests'].items()):
        heads[rule['selection'][request['profile']]].append(key)
    return {'rule': rule['rule'], 'pages': rule['rule_pages'], 'head_requests': heads,
            'support': (rule.get('evidence') or {}).get('profiles', {}),
            'pooled': (rule.get('evidence') or {}).get('pooled', {})}


def interchange(state, body):
    shape(body, ['left', 'right'])
    left, right = (view(state, {'rule': body[key]}) for key in ('left', 'right'))
    if (left['run'], left['seal']) != (right['run'], right['seal']):
        raise Rejected('comparison-source-conflict')
    differences = compare_orders(enrolled(state, left['run']), left, right)
    return {'left': left['rule'], 'right': right['rule'], 'seal': left['seal'], 'differences': differences}


def capacity_check(state, body):
    shape(body, ['rule', 'loaded', 'slots'])
    rule = view(state, {'rule': body['rule']})
    known = unique_names(body['loaded'], 'loaded')
    slots = number(body['slots'], 'slots', 1, 12)
    estimate = compatibility(rule, known)
    take = len(known) + len(estimate['need_loading'])
    return {'rule': rule['rule'], **estimate, 'slots_used': take, 'fits': take <= slots}


def registry(state, body):
    shape(body, ['run'])
    run = name(body['run'], 'run')
    group = enrolled(state, run)
    return {'run': run, 'seal': group['frozen'], 'rules': rules_for(state, run, group['frozen'])}


def head_view(state, body):
    shape(body, ['rule', 'head'])
    rule = view(state, {'rule': body['rule']})
    head = name(body['head'], 'head')
    group = enrolled(state, rule['run'])
    return {'rule': rule['rule'], 'head': head, 'active': head in rule['rule_pages'],
            'work': requests_for(group, rule, head)}
