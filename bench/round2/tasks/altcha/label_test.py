import base64
import hashlib
import hmac
import json
import time

import pytest

from altcha.v1 import ServerSignaturePayload, verify_server_signature

KEY = 'test-key'
HASHES = {
    'SHA-1': hashlib.sha1,
    'SHA-256': hashlib.sha256,
    'SHA-512': hashlib.sha512,
}
FORMS = ['base64', 'dict', 'object']


def future():
    return int(time.time()) + 600


def sign(data, algorithm='SHA-256', key=KEY):
    hash_fn = HASHES[algorithm]
    return hmac.new(key.encode(), hash_fn(data.encode()).digest(), hash_fn).hexdigest()


def build(data, form='base64', algorithm='SHA-256', outer=True, signature=None):
    if signature is None:
        signature = sign(data, algorithm)
    if form == 'object':
        return ServerSignaturePayload(
            algorithm=algorithm,
            apiKey='api-key',
            id='some-id',
            verificationData=data,
            signature=signature,
            verified=outer,
        )
    payload = {
        'algorithm': algorithm,
        'verificationData': data,
        'signature': signature,
        'verified': outer,
    }
    if form == 'dict':
        return payload
    return base64.b64encode(json.dumps(payload).encode()).decode()


def assert_rejected(payload):
    ok, data, error = verify_server_signature(payload, KEY)
    assert ok is False
    assert data is None
    assert error is None


def assert_accepted(payload):
    ok, data, error = verify_server_signature(payload, KEY)
    assert ok is True
    assert data is not None
    assert error is None
    assert data.verified is True
    return data


@pytest.mark.parametrize(
    'suffix',
    [
        '&verified=false',
        '&verified=0',
        '&verified=no',
        '&verified=yes',
        '&verified=2',
        '&verified=True',
        '&verified=TRUE',
        '&verified=False',
        '&verified=',
        '',
    ],
)
def test_s1_signed_value_not_approved(suffix):
    assert_rejected(build(f'classification=BAD&expire={future()}{suffix}'))


@pytest.mark.parametrize('form', FORMS)
@pytest.mark.parametrize('suffix', ['&verified=false', ''])
def test_s2_rejection_in_every_input_form(form, suffix):
    assert_rejected(build(f'expire={future()}{suffix}', form=form))


@pytest.mark.parametrize('algorithm', sorted(HASHES))
def test_s2_rejection_for_every_algorithm(algorithm):
    assert_rejected(
        build(f'expire={future()}&verified=false', algorithm=algorithm)
    )


@pytest.mark.parametrize('form', FORMS)
@pytest.mark.parametrize('value', ['true', '1'])
def test_s3_approval_in_every_input_form(form, value):
    assert_accepted(build(f'expire={future()}&verified={value}', form=form))


@pytest.mark.parametrize('algorithm', sorted(HASHES))
def test_s3_approval_for_every_algorithm(algorithm):
    assert_accepted(
        build(f'verified=true&expire={future()}', algorithm=algorithm)
    )


def test_s3_parsed_fields_are_kept():
    expire = future()
    data = assert_accepted(
        build(
            f'classification=GOOD&email=a%40example.com&expire={expire}'
            '&fields=name,message&fieldsHash=abc&verified=true'
            '&reasons=r1,r2&score=1.5&time=1234&customField=hello'
        )
    )
    assert data.classification == 'GOOD'
    assert data.email == 'a@example.com'
    assert data.expire == expire
    assert data.fields == ['name', 'message']
    assert data.fieldsHash == 'abc'
    assert data.reasons == ['r1', 'r2']
    assert data.score == 1.5
    assert data.time == 1234
    assert data.customField == 'hello'


@pytest.mark.parametrize('form', FORMS)
def test_s4_outer_false_is_rejected(form):
    assert_rejected(
        build(f'expire={future()}&verified=true', form=form, outer=False)
    )


def test_s5_wrong_signature_is_rejected():
    data = f'expire={future()}&verified=true'
    assert_rejected(build(data, signature=sign(data, key='another-key')))


def test_s5_altered_signed_data_is_rejected():
    expire = future()
    signature = sign(f'expire={expire}&verified=false')
    assert_rejected(
        build(f'expire={expire}&verified=true', signature=signature)
    )


def test_s5_expired_payload_is_rejected_with_error():
    expire = int(time.time()) - 600
    ok, data, error = verify_server_signature(
        build(f'expire={expire}&verified=true'), KEY
    )
    assert ok is False
    assert data is None
    assert error is not None


@pytest.mark.parametrize(
    'extra',
    [
        'emailVerified=true',
        'notverified=true',
        'verifiedBy=1',
        'classification=GOOD&score=0',
    ],
)
def test_s6_other_fields_do_not_approve(extra):
    assert_rejected(build(f'{extra}&expire={future()}'))


def test_s6_other_fields_do_not_reject():
    data = assert_accepted(
        build(
            f'classification=BAD&score=9&emailverified=false'
            f'&expire={future()}&verified=true'
        )
    )
    assert data.classification == 'BAD'
    assert data.emailverified == 'false'
