import json
import dataclasses

import pytest

from infisical_sdk import api_types
from infisical_sdk.api_types import (
    AgentVaultAccessBundle,
    AgentVaultInlineService,
    AgentVaultService,
    AgentVaultSession,
    SingleAgentVaultAccessBundleResponse,
)

ERRORS = (KeyError, TypeError, ValueError, AttributeError)

TLS = {"enabled": True, "verify": True, "ca": None}
TLS_FALSY = {"enabled": False, "verify": False, "ca": None, "servername": ""}

NEW_FIELDS = ["host", "port", "database", "tls", "description"]
OLD_OPTIONAL = [
    "hostPattern", "serverUrl", "transport", "allowedMethods",
    "allowedPathPrefixes", "credential", "customHeaders", "substitutions",
]
BUNDLE_ONLY_OPTIONAL = [
    "variableReferences", "personalValues", "createdAt", "updatedAt", "allowedTools",
]


def svc_dict(type_="postgres", **extra):
    d = {"id": "s1", "accessBundleId": "b1", "name": "svc", "type": type_}
    d.update(extra)
    return d


def inline_dict(type_="postgres", **extra):
    d = {"id": "s1", "name": "svc", "type": type_}
    d.update(extra)
    return d


def bundle_with(service):
    return SingleAgentVaultAccessBundleResponse.from_dict(
        {"accessBundle": {"id": "b1", "name": "prod", "services": [service]}}
    )


def session_with(service):
    return AgentVaultSession.from_dict(
        {"id": "x1", "status": "active", "createdAt": "2025-01-01T00:00:00Z",
         "services": [service]}
    )


def bundle_service(service):
    return bundle_with(service).accessBundle.services[0]


def session_service(service):
    return session_with(service).services[0]


DB_FIELDS = {
    "host": "db.internal", "port": 5432, "database": "orders",
    "tls": dict(TLS), "description": "Orders replica",
}


# ---------- reported case ----------

def test_issue_example_parses_and_exposes_fields():
    s = bundle_service(svc_dict(
        name="orders-db", description="Orders replica", host="db.internal",
        port=5432, database="orders", tls={"enabled": True, "verify": True, "ca": None},
    ))
    assert s.type == "postgres"
    assert s.name == "orders-db"
    assert s.accessBundleId == "b1"
    assert s.host == "db.internal"
    assert s.port == 5432
    assert s.database == "orders"
    assert s.description == "Orders replica"
    assert s.tls == {"enabled": True, "verify": True, "ca": None}
    assert s.hostPattern is None


@pytest.mark.parametrize("type_", ["postgres", "mysql", "ssh"])
@pytest.mark.parametrize("factory", [bundle_service, session_service])
def test_db_ssh_types_all_fields(type_, factory):
    s = factory(svc_dict(type_, **DB_FIELDS) if factory is bundle_service
                else inline_dict(type_, **DB_FIELDS))
    assert s.type == type_
    assert s.host == "db.internal"
    assert s.port == 5432
    assert s.database == "orders"
    assert s.tls == TLS
    assert s.description == "Orders replica"
    assert s.hostPattern is None
    assert s.serverUrl is None
    assert s.credential is None


@pytest.mark.parametrize("type_", ["postgres", "mysql", "ssh", "http", "mcp"])
def test_bundle_minimal_service_everything_else_none(type_):
    s = bundle_service(svc_dict(type_))
    assert (s.id, s.accessBundleId, s.name, s.type) == ("s1", "b1", "svc", type_)
    for f in NEW_FIELDS + OLD_OPTIONAL + BUNDLE_ONLY_OPTIONAL:
        assert getattr(s, f) is None, f


@pytest.mark.parametrize("type_", ["postgres", "mysql", "ssh", "http", "mcp"])
def test_inline_minimal_service_everything_else_none(type_):
    s = session_service(inline_dict(type_))
    assert (s.id, s.name, s.type) == ("s1", "svc", type_)
    for f in NEW_FIELDS + OLD_OPTIONAL:
        assert getattr(s, f) is None, f


@pytest.mark.parametrize("type_", ["http", "mcp"])
def test_description_on_http_and_mcp(type_):
    a = bundle_service(svc_dict(type_, hostPattern="api.example.com", description="d"))
    b = session_service(inline_dict(type_, hostPattern="api.example.com", description="d"))
    assert a.description == "d"
    assert b.description == "d"
    assert a.host is None and b.port is None


def test_description_alone_on_postgres():
    assert bundle_service(svc_dict(description="only desc")).description == "only desc"
    assert session_service(inline_dict(description="only desc")).description == "only desc"


# ---------- sessions: fetched, listed, created ----------

def test_session_with_mixed_services():
    session = AgentVaultSession.from_dict({
        "id": "x1", "status": "active", "createdAt": "t",
        "services": [
            inline_dict("http", id="a", hostPattern="api.x.com", allowedMethods=["GET"]),
            inline_dict("mcp", id="b", hostPattern="m.x.com", serverUrl="https://m", transport="sse"),
            inline_dict("postgres", id="c", host="h", port=1, database="d", tls=TLS),
            inline_dict("mysql", id="d", host="h2", port=3306, database="d2"),
            inline_dict("ssh", id="e", host="h3", port=22, description="box"),
        ],
    })
    http, mcp, pg, my, ssh = session.services
    assert http.hostPattern == "api.x.com" and http.allowedMethods == ["GET"]
    assert mcp.serverUrl == "https://m" and mcp.transport == "sse"
    assert (pg.host, pg.port, pg.database, pg.tls) == ("h", 1, "d", TLS)
    assert (my.host, my.port, my.database) == ("h2", 3306, "d2")
    assert (ssh.host, ssh.port, ssh.description, ssh.database) == ("h3", 22, "box", None)


def test_session_list_response_reads_db_services():
    candidates = [
        getattr(api_types, n) for n in dir(api_types)
        if "Session" in n and "List" in n and hasattr(getattr(api_types, n), "from_dict")
    ]
    if not candidates:
        pytest.skip("no list sessions response type")
    payload = {
        "sessions": [{
            "id": "x1", "status": "active", "createdAt": "t",
            "services": [inline_dict("mysql", host="h", port=3306, database="db")],
        }],
        "totalCount": 1,
    }
    resp = candidates[0].from_dict(payload)
    svc = resp.sessions[0].services[0]
    assert (svc.host, svc.port, svc.database) == ("h", 3306, "db")


def test_session_without_services_still_none():
    s = AgentVaultSession.from_dict({"id": "x", "status": "active", "createdAt": "t"})
    assert s.services is None


def test_session_service_roundtrip_via_session_to_dict():
    s = session_with(inline_dict("postgres", **DB_FIELDS))
    again = AgentVaultSession.from_dict(s.to_dict())
    assert again == s
    assert again.services[0].host == "db.internal"


# ---------- tls handling ----------

def test_tls_is_plain_dict_equal_to_input():
    for factory, d in ((bundle_service, svc_dict(tls=dict(TLS_FALSY))),
                       (session_service, inline_dict(tls=dict(TLS_FALSY)))):
        s = factory(d)
        assert type(s.tls) is dict
        assert s.tls == TLS_FALSY
        assert s.tls["enabled"] is False
        assert s.tls["verify"] is False
        assert "ca" in s.tls and s.tls["ca"] is None


def test_tls_nested_values_preserved():
    tls = {"enabled": True, "verify": False, "ca": "-----BEGIN-----", "extra": {"a": [1, None, False]}}
    s = bundle_service(svc_dict(tls=tls))
    assert s.tls == tls


def test_tls_empty_dict_kept():
    s = bundle_service(svc_dict(tls={}))
    assert s.tls == {}


def test_tls_explicit_null_is_none():
    assert bundle_service(svc_dict(tls=None)).tls is None


def test_tls_roundtrip_with_falsy_entries():
    s = bundle_service(svc_dict(tls=dict(TLS_FALSY)))
    again = AgentVaultService.from_dict(s.to_dict())
    assert again == s
    assert again.tls == TLS_FALSY


# ---------- falsy / edge values ----------

def test_port_zero_and_empty_strings_preserved():
    s = bundle_service(svc_dict(host="", port=0, database="", description=""))
    assert s.host == ""
    assert s.port == 0
    assert s.database == ""
    assert s.description == ""
    d = s.to_dict()
    assert d["port"] == 0 and d["host"] == ""


def test_large_values_and_unicode():
    s = bundle_service(svc_dict(host="é" * 1000, port=65535, database="数据库",
                                description="x" * 10000))
    assert s.host == "é" * 1000
    assert s.port == 65535
    assert s.database == "数据库"
    assert len(s.description) == 10000


def test_many_services_in_bundle():
    services = []
    for i in range(300):
        t = ["postgres", "mysql", "ssh", "http", "mcp"][i % 5]
        d = svc_dict(t, id=f"s{i}", name=f"n{i}")
        if t in ("postgres", "mysql", "ssh"):
            d.update(host=f"h{i}", port=i, database=f"d{i}", tls=dict(TLS))
        else:
            d.update(hostPattern=f"p{i}.com")
        services.append(d)
    b = SingleAgentVaultAccessBundleResponse.from_dict(
        {"accessBundle": {"id": "b1", "name": "prod", "services": services}}
    ).accessBundle
    assert len(b.services) == 300
    assert b.services[7].host == "h7" and b.services[7].port == 7
    assert b.services[8].hostPattern == "p8.com" and b.services[8].host is None
    assert b.services[299].type == "mysql"


# ---------- serialization ----------

@pytest.mark.parametrize("type_", ["postgres", "mysql", "ssh"])
def test_bundle_to_dict_includes_new_fields_and_drops_none(type_):
    s = bundle_service(svc_dict(type_, **DB_FIELDS))
    d = s.to_dict()
    for k, v in DB_FIELDS.items():
        assert d[k] == v
    assert d["id"] == "s1" and d["accessBundleId"] == "b1" and d["type"] == type_
    for k in OLD_OPTIONAL + BUNDLE_ONLY_OPTIONAL:
        assert k not in d, k


@pytest.mark.parametrize("type_", ["postgres", "mysql", "ssh"])
def test_inline_to_dict_includes_new_fields_and_drops_none(type_):
    s = session_service(inline_dict(type_, **DB_FIELDS))
    d = s.to_dict()
    for k, v in DB_FIELDS.items():
        assert d[k] == v
    for k in OLD_OPTIONAL:
        assert k not in d, k


def test_to_dict_omits_unset_new_fields():
    d = bundle_service(svc_dict("http", hostPattern="a.com")).to_dict()
    for k in NEW_FIELDS:
        assert k not in d
    assert d["hostPattern"] == "a.com"
    d2 = session_service(inline_dict("ssh", host="h")).to_dict()
    assert d2["host"] == "h"
    for k in ("port", "database", "tls", "description", "hostPattern"):
        assert k not in d2


def test_to_json_includes_new_fields():
    s = bundle_service(svc_dict(**DB_FIELDS))
    parsed = json.loads(s.to_json())
    for k, v in DB_FIELDS.items():
        assert parsed[k] == v
    assert "hostPattern" not in parsed
    s2 = session_service(inline_dict("mysql", **DB_FIELDS))
    parsed2 = json.loads(s2.to_json())
    for k, v in DB_FIELDS.items():
        assert parsed2[k] == v


@pytest.mark.parametrize("type_", ["postgres", "mysql", "ssh", "http", "mcp"])
def test_roundtrip_equal_bundle_service(type_):
    extra = dict(DB_FIELDS) if type_ in ("postgres", "mysql", "ssh") else {
        "hostPattern": "a.com", "description": "d"}
    s = bundle_service(svc_dict(type_, **extra))
    assert AgentVaultService.from_dict(s.to_dict()) == s
    assert AgentVaultService.from_dict(json.loads(s.to_json())) == s


@pytest.mark.parametrize("type_", ["postgres", "mysql", "ssh", "http", "mcp"])
def test_roundtrip_equal_inline_service(type_):
    extra = dict(DB_FIELDS) if type_ in ("postgres", "mysql", "ssh") else {
        "hostPattern": "a.com", "description": "d"}
    s = session_service(inline_dict(type_, **extra))
    assert AgentVaultInlineService.from_dict(s.to_dict()) == s
    assert AgentVaultInlineService.from_dict(json.loads(s.to_json())) == s


def test_bundle_to_dict_nested_contains_new_fields():
    resp = bundle_with(svc_dict(**DB_FIELDS))
    d = resp.accessBundle.to_dict()
    assert d["services"][0]["host"] == "db.internal"
    again = AgentVaultAccessBundle.from_dict(d)
    assert again == resp.accessBundle


# ---------- keyword / positional construction ----------

def test_keyword_construction_service():
    s = AgentVaultService(id="s", accessBundleId="b", name="n", type="postgres",
                          host="h", port=1, database="d", tls={"enabled": False},
                          description="x")
    assert (s.host, s.port, s.database, s.tls, s.description) == ("h", 1, "d", {"enabled": False}, "x")
    assert s.hostPattern is None


def test_keyword_construction_inline():
    s = AgentVaultInlineService(id="s", name="n", type="ssh", host="h", port=22,
                                database="d", tls={"enabled": True}, description="x")
    assert (s.host, s.port, s.database, s.tls, s.description) == ("h", 22, "d", {"enabled": True}, "x")
    assert s.hostPattern is None


def test_positional_construction_service_keeps_meaning():
    s = AgentVaultService(
        "s", "b", "n", "http", "a.com", "https://m", "sse", ["GET"], ["/v1"],
        {"type": "bearer"}, [{"n": 1}], [{"s": 1}], [{"v": 1}], {"p": 1},
        "c-at", "u-at", ["tool"],
    )
    assert (s.id, s.accessBundleId, s.name, s.type) == ("s", "b", "n", "http")
    assert s.hostPattern == "a.com"
    assert s.serverUrl == "https://m"
    assert s.transport == "sse"
    assert s.allowedMethods == ["GET"]
    assert s.allowedPathPrefixes == ["/v1"]
    assert s.credential == {"type": "bearer"}
    assert s.customHeaders == [{"n": 1}]
    assert s.substitutions == [{"s": 1}]
    assert s.variableReferences == [{"v": 1}]
    assert s.personalValues == {"p": 1}
    assert s.createdAt == "c-at" and s.updatedAt == "u-at"
    assert s.allowedTools == ["tool"]
    for f in NEW_FIELDS:
        assert getattr(s, f) is None


def test_positional_construction_inline_keeps_meaning():
    s = AgentVaultInlineService(
        "s", "n", "mcp", "a.com", "https://m", "sse", ["GET"], ["/v1"],
        {"type": "bearer"}, [{"n": 1}], [{"s": 1}],
    )
    assert (s.id, s.name, s.type, s.hostPattern) == ("s", "n", "mcp", "a.com")
    assert s.serverUrl == "https://m"
    assert s.transport == "sse"
    assert s.allowedMethods == ["GET"]
    assert s.allowedPathPrefixes == ["/v1"]
    assert s.credential == {"type": "bearer"}
    assert s.customHeaders == [{"n": 1}]
    assert s.substitutions == [{"s": 1}]
    for f in NEW_FIELDS:
        assert getattr(s, f) is None


def test_positional_required_only_service():
    s = AgentVaultService("s", "b", "n", "postgres")
    assert s.hostPattern is None and s.host is None


def test_positional_required_only_inline():
    s = AgentVaultInlineService("s", "n", "postgres")
    assert s.hostPattern is None and s.host is None


# ---------- unchanged behaviour ----------

def test_http_service_unchanged():
    s = bundle_service(svc_dict(
        "http", hostPattern="api.example.com", allowedMethods=["GET", "POST"],
        allowedPathPrefixes=["/v1"],
        credential={"type": "bearer", "token": None, "flag": False},
        customHeaders=[{"name": "X", "value": "1"}],
        substitutions=[{"key": "k"}], variableReferences=[{"a": 1}],
        personalValues={"x": 1}, createdAt="c", updatedAt="u",
    ))
    assert s.hostPattern == "api.example.com"
    assert s.allowedMethods == ["GET", "POST"]
    assert s.credential == {"type": "bearer", "token": None, "flag": False}
    assert s.customHeaders == [{"name": "X", "value": "1"}]
    assert s.createdAt == "c" and s.updatedAt == "u"
    d = s.to_dict()
    assert d["hostPattern"] == "api.example.com"
    assert "serverUrl" not in d and "host" not in d


def test_mcp_service_unchanged():
    s = session_service(inline_dict(
        "mcp", hostPattern="m.com", serverUrl="https://m.com/mcp", transport="http"))
    assert s.serverUrl == "https://m.com/mcp"
    assert s.transport == "http"
    d = s.to_dict()
    assert d["serverUrl"] == "https://m.com/mcp"


def test_allowed_tools_still_read():
    s = bundle_service(svc_dict("mcp", hostPattern="m.com", allowedTools=["a", "b"]))
    assert s.allowedTools == ["a", "b"]


def test_unknown_fields_ignored():
    s = bundle_service(svc_dict(host="h", futureField="zzz", another={"a": 1}))
    assert s.host == "h"
    assert not hasattr(s, "futureField")
    s2 = session_service(inline_dict(host="h", futureField="zzz"))
    assert s2.host == "h"
    assert "futureField" not in s2.to_dict()


@pytest.mark.parametrize("missing", ["id", "name", "type", "accessBundleId"])
def test_bundle_service_missing_required_is_error(missing):
    d = svc_dict(host="h")
    del d[missing]
    with pytest.raises(ERRORS):
        bundle_service(d)


@pytest.mark.parametrize("missing", ["id", "name", "type"])
def test_inline_service_missing_required_is_error(missing):
    d = inline_dict(host="h")
    del d[missing]
    with pytest.raises(ERRORS):
        session_service(d)


def test_inline_service_does_not_need_access_bundle_id():
    s = session_service(inline_dict("postgres", host="h"))
    assert s.host == "h"
    assert not any(f.name == "accessBundleId" for f in dataclasses.fields(AgentVaultInlineService))


def test_hostpattern_not_required_for_any_type():
    for t in ("http", "mcp", "postgres", "mysql", "ssh"):
        assert bundle_service(svc_dict(t)).hostPattern is None
        assert session_service(inline_dict(t)).hostPattern is None


def test_bundle_without_services_unchanged():
    r = SingleAgentVaultAccessBundleResponse.from_dict(
        {"accessBundle": {"id": "b1", "name": "prod"}})
    assert r.accessBundle.services is None
    assert r.accessBundle.id == "b1"


def test_equality_distinguishes_new_fields():
    a = bundle_service(svc_dict(host="h1", port=1))
    b = bundle_service(svc_dict(host="h2", port=1))
    c = bundle_service(svc_dict(host="h1", port=1))
    assert a != b
    assert a == c
