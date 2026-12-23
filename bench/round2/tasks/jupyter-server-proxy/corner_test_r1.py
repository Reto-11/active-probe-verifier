import asyncio
from types import SimpleNamespace

import pytest
from jupyter_server.base.handlers import JupyterHandler
from tornado import web
from tornado.httpclient import AsyncHTTPClient
from tornado.httpserver import HTTPServer
from tornado.testing import bind_unused_port

from jupyter_server_proxy.handlers import setup_handlers


class Backend(web.RequestHandler):
    def get(self):
        self.write('backend')


@pytest.fixture
def get(monkeypatch):
    async def prepare(self, *args, **kwargs):
        self.current_user = 'tester'

    monkeypatch.setattr(JupyterHandler, 'prepare', prepare)
    monkeypatch.setattr(JupyterHandler, 'write_error', web.RequestHandler.write_error)

    def run(path):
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
                url = f'http://127.0.0.1:{front_port}' + path.format(port=backend_port)
                client = AsyncHTTPClient(force_instance=True)
                return await asyncio.wait_for(client.fetch(url, raise_error=False), 30)
            finally:
                front.stop()
                backend.stop()

        return asyncio.run(main())

    return run


def test_s1_vulgar_fraction_in_host_is_forbidden(get):
    # '%C2%BD' decodes to U+00BD '½', which is neither a letter nor a digit.
    assert get('/proxy/a%C2%BDb:{port}/').code == 403
