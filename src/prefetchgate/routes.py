"""Action registry with explicit transaction access for serving and measurements."""
from importlib import import_module

from .wire import Rejected


def handler(module, operation):
    def invoke(state, body):
        service = import_module(f'.{module}.service', __package__)
        return getattr(service, operation)(state, body)

    return invoke


READS = {
    'catalog': handler('catalog', 'inspect'), 'request': handler('catalog', 'request'), 'run-status': handler('catalog', 'status'),
    'sample': handler('samples', 'sample_view'), 'shard': handler('samples', 'shard_view'), 'samples': handler('samples', 'inventory'),
    'shard-inventory': handler('samples', 'shard_inventory'), 'fit-card': handler('pairfit', 'read_fit'), 'fit-rank': handler('pairfit', 'inspect_fit'),
    'rule': handler('policies', 'view'), 'preview': handler('policies', 'preview'), 'head-impact': handler('policies', 'impact'),
    'map': handler('topology', 'map_view'), 'resolve': handler('topology', 'resolve'), 'splits': handler('topology', 'moves'),
    'cache': handler('cache', 'status'), 'cached-page': handler('cache', 'page'), 'fills': handler('cache', 'fills'),
    'receipt': handler('delivery', 'receipt'), 'progress': handler('delivery', 'inspect'),
}
READS.update({
    "page-index": handler('catalog', 'page_index'), "demand-coverage": handler('catalog', 'coverage'),
    "histograms": handler('samples', 'histograms'), "shard-overlap": handler('samples', 'overlap'),
    "fit-gates": handler('pairfit', 'gates'), "fit-history": handler('pairfit', 'fitting_history'),
    "rule-diff": handler('policies', 'interchange'), "rule-capacity": handler('policies', 'capacity_check'), "rule-registry": handler('policies', 'registry'),
    "map-history": handler('topology', 'map_history'), "physical-pages": handler('topology', 'physical_pages'),
    "resolve-batch": handler('topology', 'resolve_batch'), "map-lineage": handler('topology', 'lineage'),
    "dma": handler('cache', 'traced_dma'), "dma-cost": handler('cache', 'dma_cost'), "residency": handler('cache', 'residency'),
    "output": handler('delivery', 'output'), "step-log": handler('delivery', 'step_log'), "work-queue": handler('delivery', 'queue_view'),
})
READS.update({
    "fit-support": handler('pairfit', 'support_table'), "rule-head": handler('policies', 'head_view'), "map-compare": handler('topology', 'compare_history'),
    "physical-output": handler('cache', 'physical_output'), "head-capacity": handler('cache', 'head_capacity'),
    "outstanding": handler('delivery', 'outstanding_pages'), "delivered-page": handler('delivery', 'delivered_page'),
})
WRITES = {
    'open': handler('catalog', 'open_run'), 'schedule': handler('catalog', 'schedule'), 'seal': handler('catalog', 'freeze'),
    'ingest': handler('samples', 'ingest'), 'fit': handler('pairfit', 'fit'), 'commission': handler('policies', 'commission'),
    'deploy': handler('policies', 'deploy'),
    'manual': handler('policies', 'commission_manual'), 'host': handler('topology', 'provision'), 'split': handler('topology', 'split'),
    'warm': handler('cache', 'warm'), 'begin': handler('delivery', 'begin'), 'step': handler('delivery', 'step'), 'demand': handler('delivery', 'demand'),
}


def apply(archive, action, body):
    selected = READS.get(action, WRITES.get(action))
    if selected is None:
        raise Rejected('unknown-action', action=action)
    return archive.call(selected, body, action in WRITES)


def index():
    return {'GET': ['/healthz', '/routes'], 'POST': [f'/prefetch/{action}' for action in sorted(READS | WRITES)]}
