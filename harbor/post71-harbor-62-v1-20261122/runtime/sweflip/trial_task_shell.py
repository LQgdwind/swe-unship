"""Narrow host-side task-shell relay, permanently pinned to one product."""
import argparse
import json
import os
from pathlib import Path
import socketserver
import subprocess


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--socket', required=True)
    p.add_argument('--product', required=True)
    args = p.parse_args()
    socket_path = Path(args.socket)
    if socket_path.exists():
        raise RuntimeError('Existing relay socket; do not replace an active endpoint')

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            try:
                request = json.loads(self.rfile.readline(1024 * 1024))
                argv = request['argv']
                if not argv or not all(isinstance(x, str) and '\0' not in x for x in argv):
                    raise ValueError('Invalid product command')
                run = subprocess.run(['docker', 'exec', '-w', '/workspace/product',
                    args.product, 'timeout', '120', 'bash', '-lc',
                    'cd /workspace/product && exec "$@"', 'task-shell', *argv],
                    capture_output=True, timeout=140)
                response = dict(exit_code=run.returncode,
                    stdout=run.stdout[-1000000:].decode('utf-8', errors='replace'),
                    stderr=run.stderr[-1000000:].decode('utf-8', errors='replace'))
            except Exception as error:
                response = dict(exit_code=125, stdout='', stderr=str(error))
            self.wfile.write(json.dumps(response).encode() + b'\n')

    os.chdir(socket_path.parent)
    with socketserver.ThreadingUnixStreamServer(socket_path.name, Handler) as server:
        socket_path.chmod(0o666)
        server.serve_forever()


if __name__ == '__main__':
    main()
