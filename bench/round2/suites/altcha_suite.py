import base64
import dataclasses
import hashlib
import hmac
import json
import time

import pytest

from altcha.v1 import verify_server_signature

try:
    from altcha.v1 import ServerSignaturePayload
except ImportError:  # pragma: no cover
    ServerSignaturePayload = None

KEY = "test-key"
ALGOS = ["SHA-1", "SHA-256", "SHA-512"]
HASHES = {"SHA-1": hashlib.sha1, "SHA-256": hashlib.sha256, "SHA-512": hashlib.sha512}


def future():
    return int(time.time()) + 600


def sign(data, algorithm="SHA-256", key=KEY):
    h = HASHES[algorithm]
    digest = h(data.encode()).digest()
    k = key.encode() if isinstance(key, str) else key
    return hmac.new(k, digest, h).hexdigest()


def make_dict(data, algorithm="SHA-256", key=KEY, verified=True, signature=None):
    return {
        "algorithm": algorithm,
        "verificationData": data,
        "signature": sign(data, algorithm, key) if signature is None else signature,
        "verified": verified,
    }


def as_b64(d):
    return base64.b64encode(json.dumps(d).encode()).decode()


def as_obj(d):
    if ServerSignaturePayload is None:
        pytest.skip("ServerSignaturePayload not available")
    names = {f.name for f in dataclasses.fields(ServerSignaturePayload)} if dataclasses.is_dataclass(ServerSignaturePayload) else set()
    try:
        if names:
            kw = {}
            m = {
                "algorithm": d["algorithm"],
                "verification_data": d["verificationData"],
                "verificationData": d["verificationData"],
                "signature": d["signature"],
                "verified": d["verified"],
            }
            for n in names:
                if n in m:
                    kw[n] = m[n]
            return ServerSignaturePayload(**kw)
        return ServerSignaturePayload(
            algorithm=d["algorithm"],
            verification_data=d["verificationData"],
            signature=d["signature"],
            verified=d["verified"],
        )
    except TypeError:
        pytest.skip("cannot construct ServerSignaturePayload")


FORMS = {"b64": as_b64, "dict": lambda d: d, "obj": as_obj}


@pytest.fixture(params=list(FORMS))
def form(request):
    return FORMS[request.param]


@pytest.fixture(params=ALGOS)
def algo(request):
    return request.param


def run(data, form=as_b64, algorithm="SHA-256", **kw):
    return verify_server_signature(form(make_dict(data, algorithm, **kw)), KEY)


REJECT = (False, None, None)


# ---------- reported case ----------

def test_issue_example():
    data = f"classification=BAD&expire={future()}&verified=false"
    assert verify_server_signature(make_dict(data, key="secret"), "secret") == REJECT


def test_signed_false_rejected_all_forms_and_algos(form, algo):
    assert run(f"expire={future()}&verified=false", form, algo) == REJECT


def test_signed_true_accepted_all_forms_and_algos(form, algo):
    ok, data, err = run(f"expire={future()}&verified=true", form, algo)
    assert ok is True
    assert data is not None
    assert err is None


def test_signed_one_accepted(form, algo):
    ok, data, err = run(f"expire={future()}&verified=1", form, algo)
    assert ok is True and data is not None and err is None


# ---------- variations of signed value ----------

@pytest.mark.parametrize(
    "value",
    ["false", "0", "False", "FALSE", "True", "TRUE", "yes", "no", "2", "10",
     "tru", "truee", "null", "None", "on", "y", "-1", "1.0", "true,false",
     "01", "t"],
)
def test_other_signed_values_rejected(value, form):
    assert run(f"expire={future()}&verified={value}", form) == REJECT


@pytest.mark.parametrize("value", ["false", "0", "True", "yes", "2"])
def test_other_values_rejected_every_algo(value, algo):
    assert run(f"expire={future()}&verified={value}", as_b64, algo) == REJECT


def test_empty_signed_value_rejected(form):
    assert run(f"expire={future()}&verified=", form) == REJECT


def test_missing_verified_field_rejected(form, algo):
    assert run(f"expire={future()}&classification=GOOD&score=0.1", form, algo) == REJECT


def test_only_expire_rejected():
    assert run(f"expire={future()}") == REJECT


@pytest.mark.parametrize("value", ["true", "1"])
def test_approved_value_positions(value):
    e = future()
    for data in (
        f"verified={value}&expire={e}",
        f"expire={e}&verified={value}&score=0.5",
        f"classification=GOOD&verified={value}&expire={e}",
    ):
        ok, d, err = run(data)
        assert ok is True and d is not None and err is None, data


@pytest.mark.parametrize("value", ["false", "0", "nope"])
def test_rejected_value_positions(value):
    e = future()
    for data in (
        f"verified={value}&expire={e}",
        f"expire={e}&verified={value}&score=0.5",
        f"classification=GOOD&verified={value}&expire={e}",
    ):
        assert run(data) == REJECT, data


# ---------- only the field named verified counts ----------

@pytest.mark.parametrize(
    "extra",
    [
        "notverified=true",
        "myverified=1",
        "verifiedd=true",
        "Verified=true",
        "VERIFIED=1",
        "classification=true",
        "classification=verified%3Dtrue",
        "reasons=verified%3Dtrue",
        "score=1",
        "custom=true&other=1",
        "isverified=true",
        "verified_by=true",
    ],
)
def test_lookalike_fields_do_not_approve(extra, form):
    assert run(f"expire={future()}&{extra}", form) == REJECT


@pytest.mark.parametrize(
    "extra",
    [
        "verified=false&other=true",
        "classification=BAD&reasons=bad",
        "score=0&classification=BAD",
        "verified=0&myverified=true",
        "verified=false&classification=verified%3Dtrue",
    ],
)
def test_other_fields_cannot_override_rejection(extra):
    assert run(f"expire={future()}&{extra}") == REJECT


@pytest.mark.parametrize(
    "extra",
    [
        "classification=BAD",
        "classification=GOOD",
        "score=0",
        "score=9.5",
        "reasons=a,b,c",
        "custom=false",
        "country=XX&email=a%40b.c",
        "myverified=false",
    ],
)
def test_other_fields_do_not_block_approval(extra, form, algo):
    ok, data, err = run(f"expire={future()}&verified=true&{extra}", form, algo)
    assert ok is True and data is not None and err is None


# ---------- unchanged behaviour: approved data ----------

def test_approved_data_fields_parsed(form):
    e = future()
    t = int(time.time())
    qs = (
        f"classification=GOOD&country=US&detectedLanguage=en&email=a%40b.com"
        f"&expire={e}&fields=a,b&fieldsHash=abc&reasons=r1,r2&score=0.25"
        f"&time={t}&verified=true"
    )
    ok, d, err = run(qs, form)
    assert ok is True and err is None
    assert d.classification == "GOOD"
    assert d.country == "US"
    assert d.detected_language == "en"
    assert d.email == "a@b.com"
    assert d.expire == e
    assert d.fields == ["a", "b"]
    assert d.fields_hash == "abc"
    assert d.reasons == ["r1", "r2"]
    assert d.score == 0.25
    assert d.time == t


def test_verified_attribute_is_boolean_true_for_true(form):
    ok, d, _ = run(f"expire={future()}&verified=true", form)
    assert ok is True
    assert d.verified is True


def test_verified_attribute_is_boolean_true_for_one(form):
    ok, d, _ = run(f"expire={future()}&verified=1", form)
    assert ok is True
    assert d.verified is True


def test_custom_fields_preserved(form):
    ok, d, err = run(f"expire={future()}&verified=true&foo=bar&baz=qux", form)
    assert ok is True and err is None
    assert d.foo == "bar"
    assert d.baz == "qux"


def test_bytes_key():
    d = make_dict(f"expire={future()}&verified=true", key=b"bytes-key")
    ok, data, err = verify_server_signature(d, b"bytes-key")
    assert ok is True and data is not None and err is None
    d = make_dict(f"expire={future()}&verified=false", key=b"bytes-key")
    assert verify_server_signature(d, b"bytes-key") == REJECT


# ---------- unchanged: payload verified flag, signature, expiry ----------

def test_payload_verified_false_rejected_even_if_signed_true(form, algo):
    assert run(f"expire={future()}&verified=true", form, algo, verified=False) == REJECT


def test_payload_verified_false_and_signed_false_rejected(form):
    assert run(f"expire={future()}&verified=false", form, verified=False) == REJECT


def test_wrong_signature_rejected(form, algo):
    assert run(f"expire={future()}&verified=true", form, algo, signature="0" * 64) == REJECT


def test_wrong_key_rejected(form):
    assert run(f"expire={future()}&verified=true", form, key="other-key") == REJECT


def test_tampered_data_rejected():
    e = future()
    d = make_dict(f"expire={e}&verified=false")
    d["verificationData"] = f"expire={e}&verified=true"
    assert verify_server_signature(d, KEY) == REJECT
    assert verify_server_signature(as_b64(d), KEY) == REJECT


def test_signature_for_other_algorithm_rejected():
    data = f"expire={future()}&verified=true"
    d = make_dict(data, "SHA-256")
    d["algorithm"] = "SHA-512"
    assert verify_server_signature(d, KEY) == REJECT


def test_expired_rejected_with_error(form, algo):
    ok, data, err = run(f"expire={int(time.time()) - 100}&verified=true", form, algo)
    assert ok is False and data is None
    assert err is not None


def test_expired_and_rejected_still_not_ok():
    ok, data, err = run(f"expire={int(time.time()) - 100}&verified=false")
    assert ok is False and data is None


def test_missing_expire_rejected():
    ok, data, err = run("verified=true")
    assert ok is False and data is None


# ---------- malformed payloads ----------

def test_invalid_base64_rejected():
    ok, data, err = verify_server_signature("not base64 !!!", KEY)
    assert ok is False and data is None


def test_missing_required_field():
    d = make_dict(f"expire={future()}&verified=true")
    for f in ("algorithm", "verificationData", "signature", "verified"):
        broken = {k: v for k, v in d.items() if k != f}
        assert verify_server_signature(broken, KEY) == (False, None, "Invalid altcha payload")


def test_invalid_algorithm():
    d = make_dict(f"expire={future()}&verified=true")
    d["algorithm"] = "MD5"
    ok, data, err = verify_server_signature(d, KEY)
    assert ok is False and data is None and err is not None


# ---------- larger inputs ----------

def test_many_custom_fields_approved():
    qs = "&".join(f"k{i}=v{i}" for i in range(500))
    ok, d, err = run(f"expire={future()}&{qs}&verified=true")
    assert ok is True and err is None
    assert d.k0 == "v0" and d.k499 == "v499"


def test_many_custom_fields_rejected():
    qs = "&".join(f"k{i}=true" for i in range(500))
    assert run(f"expire={future()}&{qs}&verified=false") == REJECT
    assert run(f"expire={future()}&{qs}") == REJECT


def test_long_values():
    big = "x" * 50000
    ok, d, err = run(f"expire={future()}&big={big}&verified=1")
    assert ok is True and d.big == big
    assert run(f"expire={future()}&big={big}&verified=false") == REJECT


def test_repeated_calls_consistent():
    e = future()
    for _ in range(50):
        assert run(f"expire={e}&verified=false") == REJECT
        assert run(f"expire={e}&verified=true")[0] is True
