import asyncio
import socket
from types import SimpleNamespace

from jupyter_server.base.handlers import JupyterHandler
from tornado import web
from tornado.httpclient import AsyncHTTPClient, HTTPRequest
from tornado.httpserver import HTTPServer
from tornado.testing import bind_unused_port

from jupyter_server_proxy.handlers import setup_handlers


class Backend(web.RequestHandler):
    def initialize(self, seen):
        self.seen = seen

    def get(self):
        self.seen.append(self.request.uri)
        self.write('backend')


def test_s1_trademark_sign_in_host_is_forbidden(monkeypatch):
    async def prepare(self, *args, **kwargs):
        self.current_user = 'tester'

    monkeypatch.setattr(JupyterHandler, 'prepare', prepare)
    monkeypatch.setattr(JupyterHandler, 'write_error', web.RequestHandler.write_error)
    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        return real_getaddrinfo('127.0.0.1', *args, **kwargs)

    monkeypatch.setattr(socket, 'getaddrinfo', getaddrinfo)

    async def main():
        seen = []
        backend = HTTPServer(web.Application([(r'.*', Backend, {'seen': seen})]))
        sock, backend_port = bind_unused_port()
        backend.add_sockets([sock])
        app = web.Application([], base_url='/', allow_origin='*')
        setup_handlers(
            app,
            SimpleNamespace(
                host_allowlist=lambda handler, host: True,
                non_service_rewrite_response=tuple(),
            ),
        )
        front = HTTPServer(app)
        sock, front_port = bind_unused_port()
        front.add_sockets([sock])
        try:
            client = AsyncHTTPClient(force_instance=True)
            request = HTTPRequest(
                f'http://127.0.0.1:{front_port}/proxy/localhost%E2%84%A2:{backend_port}/x',
                follow_redirects=False,
            )
            response = await asyncio.wait_for(client.fetch(request, raise_error=False), 10)
            await asyncio.sleep(0.05)
            return response, seen
        finally:
            front.stop()
            backend.stop()

    response, seen = asyncio.run(main())
    assert response.code == 403
    assert seen == []
