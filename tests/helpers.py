from prefetchgate.archive import Archive
from prefetchgate.routes import apply


def call(db, action, **body):
    return apply(db, action, body)


def rows(profile='edge'):
    return [dict(id=f'{profile}{i}', profile=profile, weight=w, actual=a,
                 scores={'slow': s, 'fast': f}) for i, (w, a, s, f) in enumerate([
        (2, 1, 7, 1), (3, 2, 7, 2), (5, 2, 1, 3), (7, 3, 9, 4)])]


def prepare(db, run='r'):
    call(db, 'open', run=run, profiles=['edge'], heads=['slow','fast'])
    request = {'request':'job','profile':'edge','heads':{'slow':['beta'], 'fast':['alpha','beta']},'demand':'alpha'}
    call(db, 'schedule', run=run, requests=[request])
    return request


def fitted(db, run='r'):
    prepare(db,run)
    call(db,'ingest',run=run,shard='one',rows=rows())
    call(db,'seal',run=run)
    return call(db,'fit',run=run,min_bps=5000)


def machine(db, budget=3, slots=2):
    call(db,'host',host='worker',mapping={'alpha':'A','beta':'B','alias':'A'},backing={'A':'0caf','B':'ff'},fill_budget=budget,rule_slots=slots)


def worker(db, budget=3):
    numeric = fitted(db)
    machine(db,budget)
    call(db,'commission',run='r',card=numeric['card'],rule='signed',policy='static')
    call(db,'warm',host='worker',rule='signed')
    call(db,'begin',host='worker',rule='signed',request='job')


class Shelf:
    def setUp(self):
        self.db = Archive(':memory:')
        self.addCleanup(self.db.close)

    def call(self, action, **body):
        return call(self.db,action,**body)
