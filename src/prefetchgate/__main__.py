"""Command line for prefetch rule training, staging and worker read-back."""
import argparse
import json
from pathlib import Path
import sys

from .archive import Archive
from .routes import READS, WRITES, apply, index
from .wire import Rejected, encode


def input_object(value):
    try:
        data = Path(value[1:]).read_bytes() if value.startswith('@') else value
        return json.loads(data)
    except (ValueError, OSError) as issue:
        raise Rejected('invalid-body') from issue


def main(argv=None):
    cli = argparse.ArgumentParser(prog='prefetchgate')
    cli.add_argument('--db', default=':memory:')
    actions = cli.add_subparsers(dest='action', required=True)
    for action in sorted(READS | WRITES):
        actions.add_parser(action).add_argument('body', nargs='?', default='{}')
    actions.add_parser('demo')
    actions.add_parser('routes')
    scenarios = actions.add_parser('reproduce')
    scenarios.add_argument('scenario', nargs='?', default='production',
                           choices=['production', 'alias'])
    serve = actions.add_parser('serve')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=23461)
    bench = actions.add_parser('bench')
    bench.add_argument('--count', type=int, default=128)
    bench.add_argument('--runs', type=int, default=4)
    faults = actions.add_parser('fuzz')
    faults.add_argument('--seed', type=int, default=47)
    faults.add_argument('--rounds', type=int, default=20)
    arguments = cli.parse_args(argv)
    action = arguments.action
    try:
        if action == 'routes':
            answer = index()
        elif action == 'demo':
            from .workload import demo

            answer = demo()
        elif action == 'reproduce':
            from .runbook import main as scenario

            answer = scenario([arguments.scenario])
        elif action == 'bench':
            from .workload import benchmark

            answer = benchmark(arguments.count, arguments.runs)
        elif action == 'fuzz':
            from .workload import fuzz

            answer = fuzz(arguments.seed, arguments.rounds)
        else:
            if action == 'serve' and arguments.db == ':memory:':
                raise Rejected('server-needs-file')
            archive = Archive(arguments.db)
            try:
                if action == 'serve':
                    from .server import start

                    start(archive, arguments.host, arguments.port)
                    return 0
                answer = apply(archive, action, input_object(arguments.body))
            finally:
                archive.close()
        print(encode(answer).decode())
        return int(action == 'fuzz' and answer['mismatch'] is not None)
    except Rejected as issue:
        print(encode(issue.fields).decode(), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
