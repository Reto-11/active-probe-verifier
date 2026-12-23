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

# 'host' followed by U+1369 ETHIOPIC DIGIT ONE: only letters and a digit.
HOST = 'host\u1369'


class Backend(web.RequestHandler):
    def get(self):
        self.write('backend')


def test_s4_ethiopic_digit_host_is_proxied(monkeypatch):
    async def prepare(self, *args, **kwargs):
        self.current_user = 'tester'

    monkeypatch.setattr(JupyterHandler, 'prepare', prepare)
    monkeypatch.setattr(JupyterHandler, 'write_error', web.RequestHandler.write_error)

    # Resolve every name to the local backend, so no real DNS is needed.
    real_getaddrinfo = socket.getaddrinfo

    def fake_getaddrinfo(host, *args, **kwargs):
        return real_getaddrinfo('127.0.0.1', *args, **kwargs)

    async def main():
        backend = HTTPServer(web.Application([(r'.*', Backend)]))
        sock, backend_port = bind_unused_port()
        backend.add_sockets([sock])

        app = web.Application([], base_url='/', allow_origin='*')
        setup_handlers(
            app,
            SimpleNamespace(
                host_allowlist=lambda handler, host: host == HOST,
                non_service_rewrite_response=tuple(),
            ),
        )
        front = HTTPServer(app)
        sock, front_port = bind_unused_port()
        front.add_sockets([sock])
        monkeypatch.setattr(socket, 'getaddrinfo', fake_getaddrinfo)
        try:
            url = f'http://127.0.0.1:{front_port}/proxy/{quote(HOST)}:{backend_port}/'
            client = AsyncHTTPClient(force_instance=True)
            return await asyncio.wait_for(client.fetch(url, raise_error=False), 10)
        finally:
            front.stop()
            backend.stop()

    response = asyncio.run(main())
    assert response.code == 200
    assert response.body == b'backend'
