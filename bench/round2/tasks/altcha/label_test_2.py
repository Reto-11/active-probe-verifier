import base64
import hashlib
import hmac
import json
import time

import pytest

from altcha.v1 import ServerSignaturePayload, verify_server_signature

KEY = 'label-suite-key'
ALGOS = ['SHA-1', 'SHA-256', 'SHA-512']
FORMS = ['b64', 'dict', 'obj']


def _hashmod(algorithm):
    return {'SHA-1': hashlib.sha1, 'SHA-256': hashlib.sha256, 'SHA-512': hashlib.sha512}[algorithm]


def sign(data, algorithm='SHA-256', key=KEY):
    mod = _hashmod(algorithm)
    if isinstance(key, str):
        key = key.encode()
    return hmac.new(key, mod(data.encode()).digest(), mod).hexdigest()


def build(data, algorithm='SHA-256', form='dict', outer=True, signature=None, key=KEY):
    sig = signature if signature is not None else sign(data, algorithm, key)
    d = {
        'algorithm': algorithm,
        'apiKey': 'k',
        'id': 'i',
        'verificationData': data,
        'signature': sig,
        'verified': outer,
    }
    if form == 'dict':
        return d
    if form == 'b64':
        return base64.b64encode(json.dumps(d).encode()).decode()
    return ServerSignaturePayload(algorithm, 'k', 'i', data, sig, outer)


def future():
    return int(time.time()) + 600


@pytest.mark.parametrize('field', [
    'verified=false',
    'verified=0',
    'verified=True',
    'verified=TRUE',
    'verified=yes',
    'verified=2',
    'verified=on',
    'verified=truee',
    'verified=10',
    'verified=',
    'verified',
    '',
])
def test_s1_signed_value_not_true_or_1_is_rejected(field):
    parts = [f'classification=GOOD', f'expire={future()}']
    if field:
        parts.append(field)
    data = '&'.join(parts)
    assert verify_server_signature(build(data), KEY) == (False, None, None)


def test_s1_verified_field_first_position_false_rejected():
    data = f'verified=false&expire={future()}&score=1'
    assert verify_server_signature(build(data), KEY) == (False, None, None)


def test_s1_bytes_key_rejection():
    data = f'expire={future()}&verified=false'
    p = build(data, key=KEY.encode())
    assert verify_server_signature(p, KEY.encode()) == (False, None, None)


def test_s1_repeated_calls_stay_rejected_and_approval_unaffected():
    bad = build(f'expire={future()}&verified=false')
    good = build(f'expire={future()}&verified=true')
    for _ in range(3):
        assert verify_server_signature(bad, KEY) == (False, None, None)
        ok, data, err = verify_server_signature(good, KEY)
        assert ok is True and data is not None and err is None


@pytest.mark.parametrize('algorithm', ALGOS)
@pytest.mark.parametrize('form', FORMS)
@pytest.mark.parametrize('value', ['false', 'TRUE', None])
def test_s2_rejection_every_form_and_algorithm(algorithm, form, value):
    data = f'classification=GOOD&expire={future()}'
    if value is not None:
        data += f'&verified={value}'
    p = build(data, algorithm=algorithm, form=form)
    assert verify_server_signature(p, KEY) == (False, None, None)


@pytest.mark.parametrize('algorithm', ALGOS)
@pytest.mark.parametrize('form', FORMS)
@pytest.mark.parametrize('value', ['true', '1'])
def test_s3_approval_every_form_and_algorithm(algorithm, form, value):
    exp = future()
    data = f'classification=GOOD&email=a%40b.c&expire={exp}&myField=hello&verified={value}'
    p = build(data, algorithm=algorithm, form=form)
    ok, d, err = verify_server_signature(p, KEY)
    assert ok is True
    assert err is None
    assert d is not None
    assert d.verified is True
    assert d.classification == 'GOOD'
    assert d.email == 'a@b.c'
    assert d.expire == exp
    assert getattr(d, 'myField') == 'hello'


def test_s3_verified_true_in_middle_with_score():
    exp = future()
    data = f'expire={exp}&verified=1&score=0.5&custom=x'
    ok, d, err = verify_server_signature(build(data, form='b64'), KEY)
    assert ok is True and err is None
    assert d.verified is True
    assert d.score == 0.5
    assert d.custom == 'x'
    assert d.to_dict()['verified'] is True


@pytest.mark.parametrize('form', FORMS)
@pytest.mark.parametrize('value', ['true', '1'])
def test_s4_outer_false_rejected_even_if_signed_true(form, value):
    data = f'expire={future()}&verified={value}'
    ok, d, _ = verify_server_signature(build(data, form=form, outer=False), KEY)
    assert ok is False
    assert d is None


@pytest.mark.parametrize('form', FORMS)
def test_s5_wrong_signature_rejected(form):
    data = f'expire={future()}&verified=true'
    p = build(data, form=form, signature='0' * 64)
    assert verify_server_signature(p, KEY) == (False, None, None)


def test_s5_wrong_key_rejected():
    data = f'expire={future()}&verified=true'
    p = build(data, key='other-key')
    assert verify_server_signature(p, KEY) == (False, None, None)


def test_s5_data_altered_after_signing_rejected():
    original = f'expire={future()}&verified=false'
    sig = sign(original)
    altered = original.replace('verified=false', 'verified=true')
    p = build(altered, signature=sig)
    assert verify_server_signature(p, KEY) == (False, None, None)


@pytest.mark.parametrize('form', FORMS)
def test_s5_expired_approval_rejected_with_error(form):
    data = f'expire={int(time.time()) - 100}&verified=true'
    ok, d, err = verify_server_signature(build(data, form=form), KEY)
    assert ok is False
    assert d is None
    assert err is not None


@pytest.mark.parametrize('extra', [
    'xverified=true',
    'verified_flag=true',
    'Verified=true',
    'isVerified=1',
    'classification=GOOD&score=1',
])
def test_s6_other_fields_do_not_approve(extra):
    data = f'{extra}&expire={future()}'
    assert verify_server_signature(build(data), KEY) == (False, None, None)


@pytest.mark.parametrize('extra', [
    'xverified=true',
    'Verified=true',
    'verified_flag=1',
    'classification=GOOD&score=1',
])
def test_s6_other_fields_do_not_override_signed_false(extra):
    data = f'{extra}&expire={future()}&verified=false'
    assert verify_server_signature(build(data), KEY) == (False, None, None)


@pytest.mark.parametrize('extra', [
    'classification=BAD&score=0',
    'xverified=false',
    'Verified=false',
    'verified_flag=0',
])
def test_s6_other_fields_do_not_block_signed_true(extra):
    data = f'{extra}&expire={future()}&verified=true'
    ok, d, err = verify_server_signature(build(data), KEY)
    assert ok is True
    assert err is None
    assert d is not None and d.verified is True
