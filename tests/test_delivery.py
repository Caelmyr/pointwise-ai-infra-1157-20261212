from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from urllib.request import Request, urlopen

from helpers import Shelf, call, worker
from prefetchgate.archive import Archive
from prefetchgate.server import respond
from prefetchgate.wire import Rejected


def args(path):
    return [sys.executable,'-B','-m','prefetchgate','--db',str(path)]


def environment():
    return dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1]/'src'))


@contextmanager
def server(path):
    with subprocess.Popen([*args(path),'serve','--port','0'],env=environment(),
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as child:
        try:
            announce = child.stdout.readline()
            if not announce:
                raise AssertionError(child.stderr.read())
            port = json.loads(announce)['port']
            yield f'http://127.0.0.1:{port}'
        finally:
            child.terminate()
            child.wait(timeout=4)


class TestDelivery(Shelf, unittest.TestCase):
    def setUp(self):
        super().setUp()
        worker(self.db)

    def step(self,event,count=1):
        return self.call('step',host='worker',request='job',event=event,count=count)

    def test_incremental_progress_delivers_actual_pages(self):
        first = self.step('first')
        last = self.step('next')
        self.assertEqual((first['cursor'],last['cursor']),(1,2))
        self.assertTrue(last['complete'])
        output = self.call('output',host='worker',request='job')
        self.assertEqual([page['hex'] for page in output['pages']],['0caf','ff'])
        self.assertEqual(output['bytes'],3)
        self.assertEqual(self.call('work-queue',host='worker')['open'],0)

    def test_repeat_does_not_increment_cursor_or_dma(self):
        one = self.step('once')
        self.step('after')
        self.assertEqual(self.step('once'),one)
        self.assertEqual(self.call('receipt',host='worker',event='once'),one)
        self.assertEqual(self.call('cache',host='worker')['used_fills'],2)
        with self.assertRaisesRegex(Rejected,'step-conflict'):
            self.step('once',2)
        log = self.call('step-log',host='worker',request='job')
        self.assertEqual([row['event'] for row in log['events']],['once','after'])

    def test_page_receipt_and_outstanding_positions(self):
        self.step('read')
        not_yet = self.call('outstanding',host='worker',request='job')['outstanding']
        self.assertEqual(not_yet,[{'logical':'beta','position':1}])
        self.assertEqual(self.call('delivered-page',host='worker',request='job',position=0)['page']['hex'],'0caf')
        with self.assertRaisesRegex(Rejected,'page-not-delivered'):
            self.call('delivered-page',host='worker',request='job',position=1)

    def test_initial_demand_read_is_a_frozen_receipt(self):
        missed = self.call('demand',host='worker',request='job')
        self.step('later')
        self.assertEqual(self.call('demand',host='worker',request='job'),missed)
        self.assertEqual(self.call('residency',host='worker',logical=['alpha'])['hits'],1)

    def test_real_cli_reads_persisted_tape(self):
        with TemporaryDirectory() as root:
            path = Path(root)/'runtime.sqlite'
            saved = Archive(path)
            worker(saved)
            expected = call(saved,'step',host='worker',request='job',event='opening',count=1)
            action = [*args(path),'receipt','{"host":"worker","event":"opening"}']
            read = subprocess.run(action,env=environment(),text=True,capture_output=True,timeout=6,check=True)
            self.assertEqual(json.loads(read.stdout),expected)

    def test_real_http_returns_original_bytes(self):
        with TemporaryDirectory() as root:
            path = Path(root)/'runtime.sqlite'
            saved = Archive(path)
            worker(saved)
            expected = call(saved,'step',host='worker',request='job',event='opening',count=1)
            with server(path) as base:
                with urlopen(base+'/healthz',timeout=3) as response:
                    self.assertTrue(json.load(response)['ready'])
                request = Request(base+'/prefetch/receipt',data=b'{"host":"worker","event":"opening"}')
                with urlopen(request,timeout=3) as response:
                    self.assertEqual(json.load(response),expected)

    def test_api_faults_are_structured(self):
        status, issue = respond(self.db,'POST','/prefetch/receipt',{'host':'worker','event':'new'})
        self.assertEqual(status,404)
        self.assertEqual(issue['error'],'unknown-receipt')
        status, issue = respond(self.db,'GET','/missing')
        self.assertEqual((status,issue['error']),(404,'no-route'))

    def test_request_replay_keeps_cursor_and_tableau(self):
        self.step('first')
        view = self.call('progress',host='worker',request='job')
        book = self.call('begin',host='worker',rule='signed',request='job')
        self.assertEqual(view['basis'],book['basis'])
        self.assertEqual(book['cursor'],1)
        self.assertFalse(book['complete'])

    def test_finished_queue_is_returned_without_extra_dma(self):
        execution = self.step('all',2)
        empty = self.step('still-complete')
        self.assertEqual(empty['sent'],[])
        self.assertEqual(empty['cursor'],execution['cursor'])
        self.assertEqual(self.call('cache',host='worker')['used_fills'],2)

    def test_unknown_job_keeps_event_name_available(self):
        with self.assertRaisesRegex(Rejected,'unknown-work'):
            self.call('step',host='worker',request='absent',event='available',count=1)
        real = self.step('available')
        self.assertEqual(real['sent'][0]['basis']['logical'],'alpha')
        self.assertEqual(self.call('receipt',event='available',host='worker'),real)
