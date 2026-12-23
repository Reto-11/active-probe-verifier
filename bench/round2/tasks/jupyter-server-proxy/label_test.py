import asyncio
import socket
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from jupyter_server.base.handlers import JupyterHandler
from tornado import web
from tornado.httpclient import AsyncHTTPClient, HTTPClientError, HTTPRequest
from tornado.httpserver import HTTPServer
from tornado.iostream import StreamClosedError
from tornado.testing import bind_unused_port
from tornado.websocket import WebSocketHandler, websocket_connect

from jupyter_server_proxy.handlers import setup_handlers


def allow_all(handler, host):
    return True


class Echo(web.RequestHandler):
    def initialize(self, seen):
        self.seen = seen

    def prepare(self):
        self.seen.append(self.request.uri)

    def reply(self):
        self.write('backend')

    get = post = put = delete = patch = options = head = reply


class EchoSocket(WebSocketHandler):
    def initialize(self, seen):
        self.seen = seen

    def prepare(self):
        self.seen.append(self.request.uri)

    def check_origin(self, origin):
        return True

    def on_message(self, message):
        self.write_message('echo ' + message)


@pytest.fixture
def serve(monkeypatch):
    # Stand in for a logged-in user; authentication is not under test.
    async def prepare(self, *args, **kwargs):
        self.current_user = 'tester'

    monkeypatch.setattr(JupyterHandler, 'prepare', prepare)
    monkeypatch.setattr(JupyterHandler, 'write_error', web.RequestHandler.write_error)

    # Every name resolves to loopback, so that no DNS lookup leaves the machine.
    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        return real_getaddrinfo('127.0.0.1', *args, **kwargs)

    monkeypatch.setattr(socket, 'getaddrinfo', getaddrinfo)

    def run(scenario, allowlist):
        async def main():
            seen = []
            backend = HTTPServer(
                web.Application(
                    [
                        (r'/ws', EchoSocket, {'seen': seen}),
                        (r'.*', Echo, {'seen': seen}),
                    ]
                )
            )
            sock, backend_port = bind_unused_port()
            backend.add_sockets([sock])

            app = web.Application([], base_url='/', allow_origin='*')
            setup_handlers(
                app,
                SimpleNamespace(
                    host_allowlist=allowlist,
                    non_service_rewrite_response=tuple(),
                ),
            )
            front = HTTPServer(app)
            sock, front_port = bind_unused_port()
            front.add_sockets([sock])
            try:
                result = await asyncio.wait_for(scenario(front_port, backend_port), 10)
                return result, seen
            finally:
                front.stop()
                backend.stop()

        return asyncio.run(main())

    return run


@pytest.fixture
def fetch(serve):
    def run(path, allowlist=allow_all, method='GET', headers=None):
        async def scenario(front_port, backend_port):
            url = f'http://127.0.0.1:{front_port}' + path.replace(
                'PORT', str(backend_port)
            )
            body = b'x' if method in ('POST', 'PUT', 'PATCH') else None
            request = HTTPRequest(
                url,
                method=method,
                body=body,
                headers=headers or {},
                follow_redirects=False,
            )
            client = AsyncHTTPClient(force_instance=True)
            return await client.fetch(request, raise_error=False)

        return serve(scenario, allowlist)

    return run


@pytest.fixture
def talk(serve):
    'Send one websocket message; the result is the reply, or None if refused.'

    def run(path, allowlist=allow_all):
        async def scenario(front_port, backend_port):
            url = f'ws://127.0.0.1:{front_port}' + path.replace(
                'PORT', str(backend_port)
            )
            try:
                conn = await websocket_connect(url)
            except (HTTPClientError, StreamClosedError):
                return None
            try:
                await conn.write_message('hello')
            except Exception:
                # The proxy has already closed the connection.
                return None
            reply = await conn.read_message()
            conn.close()
            return reply

        return serve(scenario, allowlist)

    return run


@pytest.mark.parametrize(
    'host',
    [
        '127.0.0.1%3APORT%2Fadmin',
        '127.0.0.1%2Fadmin',
        'user%40127.0.0.1',
        '127.0.0.1%3APORT',
        '127.0.0.1%3APORT%3F',
        '127.0.0.1%23',
        '%20localhost',
        'localhost%0A',
        '%0Alocalhost',
        'local%0D%0Ahost',
        'localhost%00',
        'localhost%252Fx',
        'localhost$x',
        'localhost%EF%BC%8Fx',
    ],
)
def test_s1_other_characters_are_forbidden(fetch, host):
    response, seen = fetch(f'/proxy/{host}:PORT/x')
    assert response.code == 403
    assert seen == []


@pytest.mark.parametrize('host', ['localhost\n', 'user@localhost', 'localhost/x'])
def test_s2_listed_malformed_host_is_forbidden(fetch, host):
    encoded = quote(host, safe='')
    response, seen = fetch(f'/proxy/{encoded}:PORT/x', allowlist=[host])
    assert response.code == 403
    assert seen == []


@pytest.mark.parametrize(
    'method', ['HEAD', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS']
)
def test_s3_every_method(fetch, method):
    response, seen = fetch('/proxy/user%40127.0.0.1:PORT/x', method=method)
    assert response.code == 403
    assert seen == []


def test_s3_absolute_url(fetch):
    response, seen = fetch('/proxy/absolute/user%40127.0.0.1:PORT/x')
    assert response.code == 403
    assert seen == []


def test_s3_event_stream(fetch):
    response, seen = fetch(
        '/proxy/user%40127.0.0.1:PORT/x', headers={'Accept': 'text/event-stream'}
    )
    assert response.code == 403
    assert seen == []


@pytest.mark.parametrize(
    'path',
    [
        '/proxy/127.0.0.1%3APORT%2Fws%3F:80/ws',
        '/proxy/localhost%0A:PORT/ws',
        '/proxy/absolute/user%40127.0.0.1:PORT/ws',
    ],
)
def test_s3_websocket(talk, path):
    reply, seen = talk(path)
    assert reply is None
    assert seen == []


@pytest.mark.parametrize(
    'path',
    [
        '/proxy/127.0.0.1:PORT/x',
        '/proxy/%6Cocalhost:PORT/x',
        '/proxy/_my-host.example.:PORT/x',
        '/proxy/absolute/b%C3%BCcher.example:PORT/x',
        '/proxy/absolute/' + quote('例え.テスト') + ':PORT/x',
    ],
)
def test_s4_permitted_characters_are_proxied(fetch, path):
    response, seen = fetch(path)
    assert response.code == 200
    assert response.body == b'backend'
    assert len(seen) == 1


def test_s4_websocket_is_proxied(talk):
    reply, seen = talk('/proxy/localhost:PORT/ws', allowlist=['localhost'])
    assert reply == 'echo hello'
    assert seen == ['/ws']


@pytest.mark.parametrize('host, code', [('localhost', 200), ('other.example', 403)])
def test_s5_list_still_decides(fetch, host, code):
    response, seen = fetch(f'/proxy/{host}:PORT/x', allowlist=['localhost'])
    assert response.code == code
    assert len(seen) == (1 if code == 200 else 0)


def test_s5_callable_gets_decoded_host_and_can_deny(fetch):
    asked = []

    def deny(handler, host):
        asked.append(host)
        return False

    response, seen = fetch('/proxy/b%C3%BCcher.example:PORT/x', allowlist=deny)
    assert response.code == 403
    assert seen == []
    assert set(asked) == {'bücher.example'}


def test_s5_port_only_url(fetch):
    response, seen = fetch('/proxy/PORT/x', allowlist=[])
    assert response.code == 200
    assert seen == ['/x']


def test_s5_path_and_query_are_not_restricted(fetch):
    response, seen = fetch('/proxy/127.0.0.1:PORT/a%2Fb@c:d?q=e@f:1')
    assert response.code == 200
    assert seen == ['/a/b@c:d?q=e@f:1']
