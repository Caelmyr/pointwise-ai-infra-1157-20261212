"""Host fill budgets count physical transfer records across serving steps."""
from ..wire import name, number, shape, unique_names


def warm_args(body):
    shape(body, ['host', 'rule'])
    return name(body['host'], 'host'), name(body['rule'], 'rule')


def page_args(body):
    shape(body, ['host', 'physical'])
    return name(body['host'], 'host'), name(body['physical'], 'physical')


def fill_args(body):
    shape(body, ['host'], ['start', 'count'])
    return name(body['host'], 'host'), number(body.get('start', 0), 'start'), number(body.get('count', 100), 'count', 1, 2048)


def origin_args(body):
    shape(body, ['host', 'dma'])
    return name(body['host'], 'host'), number(body['dma'], 'dma', 1)


def reasons_args(body):
    shape(body, ['host'], ['reason'])
    key = name(body['host'], 'host')
    return key, name(body['reason'], 'reason') if 'reason' in body else None


def residency_args(body):
    shape(body, ['host', 'logical'])
    return name(body['host'], 'host'), unique_names(body['logical'], 'logical')
