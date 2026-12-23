import hashlib
import json
import zipfile

import pytest

pytest_plugins = ['pytester']


def test_s4_zip_index_lists_file_in_sibling_folder_inside_source(pytester):
    pytester.makeini('[pytest]\n')
    references = pytester.mkdir('test_foo')
    reference = references / 'test_changed.txt'
    reference.write_bytes(b'old')

    index = {
        'version': 1,
        'entries': [
            {
                'nodeid': 'test_foo.py::test_changed',
                'reference': 'test_foo/test_changed.txt',
                'expected': '../files/test_foo/expected/test_changed.txt',
                'obtained': '../files/test_foo/obtained/test_changed.txt',
                'obtained_sha256': hashlib.sha256(b'new').hexdigest(),
            }
        ],
    }
    with zipfile.ZipFile(pytester.path / 'artifacts.zip', 'w') as archive:
        archive.writestr('run1/index-main.json', json.dumps(index))
        archive.writestr('files/test_foo/expected/test_changed.txt', b'old')
        archive.writestr('files/test_foo/obtained/test_changed.txt', b'new')

    result = pytester.runpytest('--regen-from=artifacts.zip')
    assert result.ret == pytest.ExitCode.OK
    assert reference.read_bytes() == b'new'
