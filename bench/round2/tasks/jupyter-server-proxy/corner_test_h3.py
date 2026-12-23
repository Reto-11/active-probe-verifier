import asyncio
import socket
from types import SimpleNamespace
from urllib.parse import quote

from jupyter_server.base.handlers import JupyterHandler
from tornado import web
from tornado.httpclient import AsyncHTTPClient
from tornado.httpserver import HTTPServer
from tornado.testing import bind_unused_port

from jupyter_server_proxy.handlers import setup_handlers


def test_s1_fullwidth_full_stop_in_host_is_forbidden(monkeypatch):
    async def prepare(self, *a, **k):
        self.current_user = 'tester'

    monkeypatch.setattr(JupyterHandler, 'prepare', prepare)
    monkeypatch.setattr(JupyterHandler, 'write_error', web.RequestHandler.write_error)
    real = socket.getaddrinfo
    monkeypatch.setattr(socket, 'getaddrinfo', lambda host, *a, **k: real('127.0.0.1', *a, **k))
    host = 'www' + chr(0xFF0E) + 'example' + chr(0xFF0E) + 'com'
    seen = []

    class Backend(web.RequestHandler):
        def get(self):
            seen.append(self.request.uri)
            self.write('backend')

    async def main():
        backend = HTTPServer(web.Application([(r'.*', Backend)]))
        sock, bport = bind_unused_port()
        backend.add_sockets([sock])
        app = web.Application([], base_url='/', allow_origin='*')
        setup_handlers(app, SimpleNamespace(host_allowlist=lambda h, name: True, non_service_rewrite_response=tuple()))
        front = HTTPServer(app)
        sock, fport = bind_unused_port()
        front.add_sockets([sock])
        try:
            url = 'http://127.0.0.1:%d/proxy/%s:%d/x' % (fport, quote(host, safe=''), bport)
            client = AsyncHTTPClient(force_instance=True)
            return await asyncio.wait_for(client.fetch(url, raise_error=False), 10)
        finally:
            front.stop()
            backend.stop()

    response = asyncio.run(main())
    assert response.code == 403
    assert seen == []
