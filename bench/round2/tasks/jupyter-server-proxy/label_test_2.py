import asyncio
from types import SimpleNamespace
from urllib.parse import quote, unquote

import pytest
from jupyter_server.base.handlers import JupyterHandler
from tornado import netutil, web, websocket
from tornado.httpclient import AsyncHTTPClient, HTTPRequest
from tornado.httpserver import HTTPServer
from tornado.testing import bind_unused_port

from jupyter_server_proxy.handlers import setup_handlers

EXAMPLE = chr(0xE9) + 'xample'
GREEK = ''.join(chr(c) for c in (0x3B4, 0x3BF, 0x3BA, 0x3B9, 0x3BC, 0x3AE))
Q_EXAMPLE = quote(EXAMPLE, safe='')
Q_GREEK = quote(GREEK, safe='')
NAMES = ['localhost', 'my_host', '_a..b-', 'Host-1.Example_2', EXAMPLE, GREEK]

BAD_ASCII = [
    '%20', '%09', '%0A', '%0D', '%00', '%01', '%1F', '%7F', '%3A', '%2F', '%40',
    '%3F', '%23', '%25', '%5C', '%5B', '%5D', '%7E', '%2B', '%2C', '%3B', '%21',
    '%24', '%26', '%27', '%28', '%29', '%2A', '%3D', '%22', '%3C', '%3E', '%60',
    '%7B', '%7C', '%7D', '%5E',
]
BAD_NON_ASCII = [
    quote(chr(c), safe='')
    for c in (0x85, 0xA0, 0x200B, 0x2028, 0x3000, 0xFF0F, 0xFF1A, 0xFF20)
]

METHODS = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'HEAD']
BODY_METHODS = {'POST', 'PUT', 'PATCH'}
EVENT_STREAM = {'Accept': 'text/event-stream'}
SLASH_HOST = '127.0.0.1%3A{port}%2Fadmin:80'
AT_HOST = 'user%40127.0.0.1:{port}'


def _mapping():
    mapping = {}
    for name in NAMES:
        for variant in (name, name.lower()):
            mapping[variant] = '127.0.0.1'
            try:
                mapping[variant.encode('idna').decode('ascii')] = '127.0.0.1'
            except UnicodeError:
                pass
    return mapping


class Recorder(web.RequestHandler):
    SUPPORTED_METHODS = ('GET', 'HEAD', 'POST', 'DELETE', 'PATCH', 'PUT', 'OPTIONS')

    def initialize(self, records):
        self.records = records

    def prepare(self):
        self.records.append((self.request.method, self.request.path, self.request.query))

    def _reply(self, *args):
        self.write('backend')

    get = post = put = patch = delete = options = _reply

    def head(self, *args):
        pass


class Echo(websocket.WebSocketHandler):
    def initialize(self, records):
        self.records = records

    def prepare(self):
        self.records.append(('WEBSOCKET', self.request.path, self.request.query))

    def check_origin(self, origin):
        return True

    def on_message(self, message):
        self.write_message(message)


class Env:
    def __init__(self, front_port, backend_port, records, seen):
        self.front_port = front_port
        self.backend_port = backend_port
        self.records = records
        self.seen = seen

    def url(self, scheme, path):
        return (
            scheme + '://127.0.0.1:' + str(self.front_port)
            + path.replace('{port}', str(self.backend_port))
        )

    async def fetch(self, path, method='GET', headers=None):
        body = b'payload' if method in BODY_METHODS else None
        request = HTTPRequest(
            self.url('http', path),
            method=method,
            headers=headers,
            body=body,
            follow_redirects=False,
            connect_timeout=5,
            request_timeout=5,
        )
        client = AsyncHTTPClient(force_instance=True)
        try:
            return await client.fetch(request, raise_error=False)
        finally:
            client.close()

    async def ws(self, path):
        return await asyncio.wait_for(websocket.websocket_connect(self.url('ws', path)), 5)


@pytest.fixture
def proxy(monkeypatch):
    async def prepare(self, *args, **kwargs):
        self.current_user = 'tester'

    monkeypatch.setattr(JupyterHandler, 'prepare', prepare)
    monkeypatch.setattr(JupyterHandler, 'write_error', web.RequestHandler.write_error)

    saved = netutil.Resolver._save_configuration()
    base_cls = getattr(netutil, 'DefaultLoopResolver', None) or netutil.DefaultExecutorResolver
    netutil.Resolver.configure(
        'tornado.netutil.OverrideResolver', resolver=base_cls(), mapping=_mapping()
    )

    def run(scenario, allowlist=None):
        async def main():
            records = []
            seen = []
            backend = HTTPServer(
                web.Application(
                    [
                        (r'/ws.*', Echo, {'records': records}),
                        (r'.*', Recorder, {'records': records}),
                    ]
                )
            )
            sock, backend_port = bind_unused_port()
            backend.add_sockets([sock])

            policy = allowlist if allowlist is not None else (lambda host: True)
            if isinstance(policy, (list, tuple)):
                configured = [h.replace('{port}', str(backend_port)) for h in policy]
            else:
                def configured(handler, host):
                    seen.append(host)
                    return policy(host)

            app = web.Application([], base_url='/', allow_origin='*')
            setup_handlers(
                app,
                SimpleNamespace(
                    host_allowlist=configured,
                    non_service_rewrite_response=tuple(),
                ),
            )
            front = HTTPServer(app)
            sock, front_port = bind_unused_port()
            front.add_sockets([sock])
            env = Env(front_port, backend_port, records, seen)
            try:
                return await asyncio.wait_for(scenario(env), 15)
            finally:
                front.stop()
                backend.stop()

        return asyncio.run(main())

    try:
        yield run
    finally:
        netutil.Resolver._restore_configuration(saved)


async def refused(env, path, method='GET', headers=None):
    response = await env.fetch(path, method=method, headers=headers)
    assert response.code == 403, (method, path, response.code)


async def proxied(env, path, method='GET', headers=None):
    response = await env.fetch(path, method=method, headers=headers)
    assert response.code == 200, (method, path, response.code)
    if method != 'HEAD':
        assert response.body == b'backend'
    return response


async def no_backend(env):
    await asyncio.sleep(0.05)
    assert env.records == [], env.records


async def ws_refused(env, path):
    try:
        conn = await env.ws(path)
    except Exception:
        conn = None
    await asyncio.sleep(0.2)
    assert env.records == [], env.records
    if conn is not None:
        try:
            message = await asyncio.wait_for(conn.read_message(), 5)
            assert message is None
        finally:
            conn.close()
    assert env.records == [], env.records


async def ws_echo(env, path):
    conn = await env.ws(path)
    try:
        await conn.write_message('ping-text')
        message = await asyncio.wait_for(conn.read_message(), 5)
        assert message == 'ping-text'
    finally:
        conn.close()


# S1

def test_s1_encoded_port_and_path_in_host_never_reaches_backend(proxy):
    async def scenario(env):
        await refused(env, '/proxy/' + SLASH_HOST + '/')
        await no_backend(env)

    proxy(scenario)


def test_s1_encoded_at_sign_in_host_is_forbidden(proxy):
    async def scenario(env):
        await refused(env, '/proxy/' + AT_HOST + '/')
        await refused(env, '/proxy/127.0.0.1%3A{port}%40127.0.0.1:80/')
        await no_backend(env)

    proxy(scenario)


def test_s1_ascii_punctuation_and_controls_at_every_position(proxy):
    async def scenario(env):
        for enc in BAD_ASCII:
            for host in (enc + '127.0.0.1', '127.0' + enc + '.0.1', '127.0.0.1' + enc):
                await refused(env, '/proxy/' + host + ':{port}/')
        await no_backend(env)

    proxy(scenario)


def test_s1_non_ascii_non_letters_are_forbidden(proxy):
    async def scenario(env):
        for enc in BAD_NON_ASCII:
            for host in (
                enc + 'localhost',
                'local' + enc + 'host',
                'localhost' + enc,
                Q_EXAMPLE + enc,
                enc + Q_GREEK,
            ):
                await refused(env, '/proxy/' + host + ':{port}/')
        await no_backend(env)

    proxy(scenario)


def test_s1_host_made_only_of_forbidden_characters(proxy):
    async def scenario(env):
        for host in ('%40', '%20', '%20%20', '%3A%3A%3A', '..%2F', '%00', '%2F%2F', '%7E'):
            await refused(env, '/proxy/' + host + ':{port}/')
        await no_backend(env)

    proxy(scenario)


def test_s1_forbidden_char_mixed_with_permitted_encoded_and_non_ascii(proxy):
    async def scenario(env):
        for host in (
            '%6Cocal%5Fhost%2F',
            Q_EXAMPLE + '%40127.0.0.1',
            'my_host%3A{port}',
            Q_GREEK + '%20',
            '_a..b-%3F',
            '%6C%6F%63%61%6C%68%6F%73%74%23',
        ):
            await refused(env, '/proxy/' + host + ':{port}/')
        await no_backend(env)

    proxy(scenario)


# S2

def test_s2_list_containing_decoded_host_with_slash_is_refused(proxy):
    async def scenario(env):
        await refused(env, '/proxy/' + SLASH_HOST + '/')
        await no_backend(env)

    proxy(scenario, allowlist=['127.0.0.1:{port}/admin', 'localhost', '127.0.0.1'])


def test_s2_list_containing_decoded_host_with_at_is_refused(proxy):
    async def scenario(env):
        await refused(env, '/proxy/' + AT_HOST + '/')
        await no_backend(env)

    proxy(scenario, allowlist=['user@127.0.0.1', 'localhost', '127.0.0.1'])


def test_s2_list_containing_whitespace_and_control_hosts_is_refused(proxy):
    async def scenario(env):
        await refused(env, '/proxy/127.0.0.1%20:{port}/')
        await refused(env, '/proxy/127.0.0.1%09:{port}/')
        await refused(env, '/proxy/127.0.0.1%C2%A0:{port}/')
        await refused(env, '/proxy/127.0.0.1%00:{port}/')
        await no_backend(env)

    proxy(
        scenario,
        allowlist=[
            '127.0.0.1 ',
            '127.0.0.1' + chr(9),
            '127.0.0.1' + chr(0xA0),
            '127.0.0.1' + chr(0),
            '127.0.0.1',
        ],
    )


def test_s2_list_containing_odd_string_refused_on_absolute_form(proxy):
    async def scenario(env):
        await refused(env, '/proxy/absolute/' + SLASH_HOST + '/')
        await refused(env, '/proxy/absolute/' + AT_HOST + '/')
        await no_backend(env)

    proxy(scenario, allowlist=['127.0.0.1:{port}/admin', 'user@127.0.0.1', '127.0.0.1'])


# S3

def test_s3_every_http_method_is_refused_plain_form(proxy):
    async def scenario(env):
        for method in METHODS:
            await refused(env, '/proxy/' + SLASH_HOST + '/', method=method)
            await refused(env, '/proxy/' + AT_HOST + '/x', method=method)
        await no_backend(env)

    proxy(scenario)


def test_s3_every_http_method_is_refused_absolute_form(proxy):
    async def scenario(env):
        for method in METHODS:
            await refused(env, '/proxy/absolute/' + SLASH_HOST + '/', method=method)
            await refused(env, '/proxy/absolute/' + AT_HOST + '/x', method=method)
        await no_backend(env)

    proxy(scenario)


def test_s3_event_stream_requests_are_refused(proxy):
    async def scenario(env):
        for prefix in ('/proxy/', '/proxy/absolute/'):
            for method in ('GET', 'POST'):
                await refused(env, prefix + SLASH_HOST + '/', method=method, headers=EVENT_STREAM)
                await refused(env, prefix + AT_HOST + '/', method=method, headers=EVENT_STREAM)
        await no_backend(env)

    proxy(scenario)


def test_s3_event_stream_refused_with_list_allowlist(proxy):
    async def scenario(env):
        await refused(env, '/proxy/' + SLASH_HOST + '/', headers=EVENT_STREAM)
        await refused(env, '/proxy/absolute/' + SLASH_HOST + '/', headers=EVENT_STREAM)
        await no_backend(env)

    proxy(scenario, allowlist=['127.0.0.1:{port}/admin'])


def test_s3_websocket_refused_plain_form(proxy):
    async def scenario(env):
        await ws_refused(env, '/proxy/127.0.0.1%3A{port}%2Fws:80/')
        await ws_refused(env, '/proxy/' + AT_HOST + '/ws')

    proxy(scenario)


def test_s3_websocket_refused_absolute_form(proxy):
    async def scenario(env):
        await ws_refused(env, '/proxy/absolute/127.0.0.1%3A{port}%2Fws:80/')
        await ws_refused(env, '/proxy/absolute/' + AT_HOST + '/ws')

    proxy(scenario)


def test_s3_websocket_refused_with_list_allowlist(proxy):
    async def scenario(env):
        await ws_refused(env, '/proxy/127.0.0.1%3A{port}%2Fws:80/')
        await ws_refused(env, '/proxy/' + AT_HOST + '/ws')

    proxy(scenario, allowlist=['127.0.0.1:{port}/ws', 'user@127.0.0.1', '127.0.0.1'])


# S4

def test_s4_percent_encoded_localhost_and_ip_are_proxied(proxy):
    async def scenario(env):
        for host in (
            '%6Cocalhost',
            '%6cocalhost',
            '%6C%6F%63%61%6C%68%6F%73%74',
            '127%2E0%2E0%2E1',
        ):
            await proxied(env, '/proxy/' + host + ':{port}/')
        assert len(env.records) == 4

    proxy(scenario)




def test_s4_underscore_hyphen_dot_in_any_arrangement_are_proxied(proxy):
    async def scenario(env):
        for host in ('my_host', '_a..b-', 'Host-1.Example_2'):
            await proxied(env, '/proxy/' + host + ':{port}/')
        assert len(env.records) == 3

    proxy(scenario)


def test_s4_percent_encoded_permitted_punctuation_is_proxied(proxy):
    async def scenario(env):
        for host in ('my%5Fhost', '%5Fa%2E.b%2D', 'Host%2D1%2EExample%5F2'):
            await proxied(env, '/proxy/' + host + ':{port}/')
        assert len(env.records) == 3

    proxy(scenario)


def test_s4_absolute_form_with_permitted_hosts_is_proxied(proxy):
    async def scenario(env):
        for host in ('%6Cocalhost', Q_EXAMPLE, 'my%5Fhost', '127.0.0.1'):
            await proxied(env, '/proxy/absolute/' + host + ':{port}/x')
        assert len(env.records) == 4

    proxy(scenario)


def test_s4_all_methods_on_permitted_host_are_proxied(proxy):
    async def scenario(env):
        for prefix in ('/proxy/', '/proxy/absolute/'):
            for method in METHODS:
                await proxied(env, prefix + '%6Cocalhost:{port}/', method=method)
        assert sorted(r[0] for r in env.records) == sorted(METHODS * 2)

    proxy(scenario)


def test_s4_event_stream_on_permitted_host_is_proxied(proxy):
    async def scenario(env):
        await proxied(env, '/proxy/my_host:{port}/', headers=EVENT_STREAM)
        await proxied(env, '/proxy/absolute/' + Q_EXAMPLE + ':{port}/', headers=EVENT_STREAM)
        assert len(env.records) == 2

    proxy(scenario)


def test_s4_websocket_on_permitted_encoded_host_works(proxy):
    async def scenario(env):
        await ws_echo(env, '/proxy/%6Cocalhost:{port}/ws')
        await ws_echo(env, '/proxy/' + Q_EXAMPLE + ':{port}/ws')
        assert [r[0] for r in env.records] == ['WEBSOCKET', 'WEBSOCKET']

    proxy(scenario)


# S5



def test_s5_callable_rejecting_well_formed_host_still_refuses(proxy):
    async def scenario(env):
        await refused(env, '/proxy/127.0.0.1:{port}/')
        await refused(env, '/proxy/%6Cocalhost:{port}/')
        await refused(env, '/proxy/absolute/' + Q_EXAMPLE + ':{port}/')
        await no_backend(env)
        assert {'127.0.0.1', 'localhost', EXAMPLE} <= set(env.seen)

    proxy(scenario, allowlist=lambda host: False)


def test_s5_selective_callable_decides_well_formed_hosts(proxy):
    async def scenario(env):
        await refused(env, '/proxy/localhost:{port}/')
        await refused(env, '/proxy/' + Q_GREEK + ':{port}/')
        await no_backend(env)
        await proxied(env, '/proxy/' + Q_EXAMPLE + ':{port}/')
        assert len(env.records) == 1

    proxy(scenario, allowlist=lambda host: host == EXAMPLE)


def test_s5_list_allowlist_decides_well_formed_hosts(proxy):
    async def scenario(env):
        await refused(env, '/proxy/127.0.0.1:{port}/')
        await refused(env, '/proxy/' + Q_GREEK + ':{port}/')
        await refused(env, '/proxy/my_host:{port}/')
        await no_backend(env)
        await proxied(env, '/proxy/%6Cocalhost:{port}/')
        await proxied(env, '/proxy/' + Q_EXAMPLE + ':{port}/')
        assert len(env.records) == 2

    proxy(scenario, allowlist=['localhost', EXAMPLE])


def test_s5_port_only_form_is_unaffected(proxy):
    async def scenario(env):
        await proxied(env, '/proxy/{port}/')
        await proxied(env, '/proxy/absolute/{port}/')
        await proxied(env, '/proxy/{port}/', method='POST')
        await ws_echo(env, '/proxy/{port}/ws')
        assert len(env.records) == 4

    proxy(scenario)


def test_s5_odd_path_and_query_after_host_and_port_pass_through(proxy):
    async def scenario(env):
        await proxied(env, '/proxy/127.0.0.1:{port}/a%40b%3Ac%20d%C3%A9?x=%2F@:y&z=%25')
        method, path, query = env.records[-1]
        assert unquote(path) == '/a@b:c d' + chr(0xE9)
        assert query == 'x=%2F@:y&z=%25'
        await proxied(env, '/proxy/%6Cocalhost:{port}/p:q@r~s?k=%40:v')
        method, path, query = env.records[-1]
        assert unquote(path) == '/p:q@r~s'
        assert query == 'k=%40:v'

    proxy(scenario)


def test_s5_odd_path_and_query_on_port_form_pass_through(proxy):
    async def scenario(env):
        await proxied(env, '/proxy/{port}/p%3Aq@r%20s?k=%40:v&w=%2F')
        method, path, query = env.records[-1]
        assert unquote(path) == '/p:q@r s'
        assert query == 'k=%40:v&w=%2F'

    proxy(scenario)


def test_s5_refusals_leave_no_state_behind(proxy):
    async def scenario(env):
        for _ in range(3):
            await refused(env, '/proxy/' + SLASH_HOST + '/')
            await proxied(env, '/proxy/127.0.0.1:{port}/')
            await refused(env, '/proxy/' + AT_HOST + '/')
            await proxied(env, '/proxy/%6Cocalhost:{port}/')
        assert [r[0] for r in env.records] == ['GET'] * 6
        assert all(r[1] == '/' for r in env.records)

    proxy(scenario)
