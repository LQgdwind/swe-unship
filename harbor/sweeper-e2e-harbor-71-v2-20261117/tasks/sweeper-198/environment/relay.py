"""A product-only command relay; no Docker socket or host command API."""
import asyncio
import json
import os
from pathlib import Path
import socketserver
import subprocess
import threading


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            argv = json.loads(self.rfile.readline(1024 * 1024))['argv']
            if not argv or not all(isinstance(x, str) and '\0' not in x for x in argv):
                raise ValueError('Invalid product command')
            run = subprocess.run(['nsenter', '--target', '1', '--mount',
                '--root=/proc/1/root', '--wd=/proc/1/root/workspace/product', '--',
                'timeout', '120', 'bash', '-lc', 'exec "$@"', 'task-shell', *argv],
                capture_output=True, timeout=140, env=dict(os.environ,
                    GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='safe.directory',
                    GIT_CONFIG_VALUE_0='/workspace/product'))
            result = dict(exit_code=run.returncode,
                stdout=run.stdout[-1000000:].decode(errors='replace'),
                stderr=run.stderr[-1000000:].decode(errors='replace'))
        except Exception as error:
            result = dict(exit_code=125, stdout='', stderr=str(error))
        self.wfile.write(json.dumps(result).encode() + b'\n')


async def forward(reader, writer):
    try:
        remote_reader, remote_writer = await asyncio.open_connection('127.0.0.1', 3000)
        async def copy(source, target):
            try:
                while body := await source.read(65536):
                    target.write(body)
                    await target.drain()
            finally:
                target.close()
        await asyncio.gather(copy(reader, remote_writer), copy(remote_reader, writer))
    except OSError:
        writer.close()


async def bridge():
    async with await asyncio.start_server(forward, '127.0.0.1', 13200) as server:
        await server.serve_forever()


def main():
    endpoint = Path('/trial-relay/socket')
    endpoint.unlink(missing_ok=True)
    server = socketserver.ThreadingUnixStreamServer(str(endpoint), Handler)
    endpoint.chmod(0o666)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    asyncio.run(bridge())


if __name__ == '__main__':
    main()
