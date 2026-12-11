"""A persisted request cursor is tied to an exact rule but resolves live pages."""
from ..wire import name, number, shape


def begin_args(body):
    shape(body, ['host', 'rule', 'request'])
    return tuple(name(body[key], key) for key in ('host', 'rule', 'request'))


def work_args(body):
    shape(body, ['host', 'request'])
    return name(body['host'], 'host'), name(body['request'], 'request')


def step_args(body):
    shape(body, ['host', 'request', 'event', 'count'])
    host = name(body['host'], 'host')
    request = name(body['request'], 'request')
    event = name(body['event'], 'event')
    return host, request, event, number(body['count'], 'count', 1, 1024)


def receipt_args(body):
    shape(body, ['host', 'event'])
    return name(body['host'], 'host'), name(body['event'], 'event')


def inspect_args(body):
    shape(body, ['host', 'request'], ['start'])
    start = number(body.get('start', 0), 'start')
    return name(body['host'], 'host'), name(body['request'], 'request'), start
