"""Stateful serving operations and immutable material receipts."""
from ..topology.service import host_key, station
from ..wire import name, number, shape
from ..wire import lookup
from .contracts import begin_args, inspect_args, receipt_args, step_args, work_args
from .tape import get, issued, material, outstanding, page_receipt, retrieve, schedule, usage, work_status


def begin(state, body):
    from ..cache.service import require_loaded
    from ..policies.service import serve_order

    label, rule, request = begin_args(body)
    host = station(state, label)
    order = serve_order(state, rule, request)
    require_loaded(host, order)
    return {'host': label, **work_status(schedule(host, order))}


def step(state, body):
    from .tape import advance

    label, request, operation, count = step_args(body)
    host = station(state, label)
    intent = {'request': request, 'count': count}
    prior = retrieve(host, operation, intent)
    if prior is not None:
        return prior
    result = {'host': label, 'event': operation, **advance(host, get(host, request), count)}
    host['events'][operation] = {'intent': intent, 'response': result}
    return result


def demand(state, body):
    from .tape import first_demand

    label, request = work_args(body)
    host = station(state, label)
    return {'host': label, **first_demand(host, get(host, request))}


def receipt(state, body):
    label, operation = receipt_args(body)
    host = station(state, label)
    return lookup(host['events'], operation, 'receipt')['response']


def inspect(state, body):
    label, request, start = inspect_args(body)
    host = station(state, label)
    work = get(host, request)
    return {'host': label, **work_status(work), 'delivered': work['timeline'][start:]}


def output(state, body):
    label, request = work_args(body)
    host = station(state, label)
    work = get(host, request)
    delivered = material(work)
    return {'host': label, 'request': request, 'pages': delivered,
            'bytes': sum(item['bytes'] for item in delivered), 'physical': usage(work)}


def step_log(state, body):
    label, request = work_args(body)
    host = station(state, label)
    work = get(host, request)
    return {'host': label, 'request': request, 'completed_positions': work['cursor'], 'events': issued(host, request)}


def queue_view(state, body):
    label = host_key(body)
    host = station(state, label)
    units = [work_status(worker) for _, worker in sorted(host['requests'].items())]
    return {'host': label, 'requests': units, 'open': sum(not unit['complete'] for unit in units)}


def outstanding_pages(state, body):
    label, request = work_args(body)
    host = station(state, label)
    return {'host': label, 'request': request, 'outstanding': outstanding(get(host, request))}


def delivered_page(state, body):
    shape(body, ['host', 'request', 'position'])
    label = name(body['host'], 'host')
    request = name(body['request'], 'request')
    position = number(body['position'], 'position')
    host = station(state, label)
    return {'host': label, 'request': request, 'page': page_receipt(get(host, request), position)}
