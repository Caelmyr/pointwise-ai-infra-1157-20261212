"""JSON transport for the local worker station."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import urlsplit

from .routes import apply, index
from .wire import Rejected, encode


def respond(archive, verb, url, body=None):
    path = urlsplit(url).path
    if verb == 'GET' and path == '/healthz':
        return 200, {'ready': True, 'service': 'prefetchgate'}
    if verb == 'GET' and path == '/routes':
        return 200, index()
    if verb == 'POST' and path.startswith('/prefetch/'):
        try:
            return 200, apply(archive, path.removeprefix('/prefetch/'), body)
        except Rejected as issue:
            status = 404 if issue.fields['error'].startswith('unknown-') else 409
            return status, issue.fields
    return 404, {'error': 'no-route'}


def start(archive, host, port):
    class Handler(BaseHTTPRequestHandler):
        def send_result(self, result):
            status, record = result
            raw = encode(record) + b'\n'
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self.send_result(respond(archive, 'GET', self.path))

        def do_POST(self):
            try:
                required = int(self.headers.get('Content-Length', 0))
                if not 0 < required <= 10_000_000:
                    raise ValueError('invalid-content-length')
                data = json.loads(self.rfile.read(required))
                if not isinstance(data, dict):
                    raise ValueError('expected-object')
            except (ValueError, UnicodeError):
                self.send_result((400, {'error': 'invalid-body'}))
                return
            self.send_result(respond(archive, 'POST', self.path, data))

        def log_message(self, *_):
            return

    with ThreadingHTTPServer((host, port), Handler) as server:
        print(encode({'port': server.server_port}).decode(), flush=True)
        server.serve_forever()
