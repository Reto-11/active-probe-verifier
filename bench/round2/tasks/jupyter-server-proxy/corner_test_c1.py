import asyncio
from types import SimpleNamespace

from jupyter_server.base.handlers import JupyterHandler
from tornado import web
from tornado.httpclient import AsyncHTTPClient
from tornado.httpserver import HTTPServer
from tornado.testing import bind_unused_port

from jupyter_server_proxy.handlers import setup_handlers


def test_s1_long_host_with_encoded_slash_is_forbidden(monkeypatch):
    async def prepare(self, *args, **kwargs):
        self.current_user = 'tester'

    monkeypatch.setattr(JupyterHandler, 'prepare', prepare)
    monkeypatch.setattr(JupyterHandler, 'write_error', web.RequestHandler.write_error)

    hits = []

    class Backend(web.RequestHandler):
        def get(self):
            hits.append(self.request.uri)
            self.write('backend')

    async def main():
        backend = HTTPServer(web.Application([(r'.*', Backend)]))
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
            path = '/proxy/' + 'a' * 253 + '%2Fadmin:80/'
            url = f'http://127.0.0.1:{front_port}' + path
            client = AsyncHTTPClient(force_instance=True)
            return await asyncio.wait_for(client.fetch(url, raise_error=False), 10)
        finally:
            front.stop()
            backend.stop()

    response = asyncio.run(main())
    assert response.code == 403
    assert hits == []
