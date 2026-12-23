import hashlib
import json
import zipfile

import pytest

pytest_plugins = ['pytester']


@pytest.fixture
def project(pytester):
    pytester.makeini('[pytest]\n')
    pytester.makepyfile(
        test_foo='''
        def test_changed(file_regression):
            file_regression.check('new', extension='.txt')
        '''
    )
    references = pytester.mkdir('test_foo')
    (references / 'test_changed.txt').write_text('old')
    return references


def test_s4_zip_index_lists_file_in_sibling_folder_inside_source(pytester, project):
    index = {
        'version': 1,
        'entries': [
            {
                'nodeid': 'test_foo.py::test_changed',
                'reference': 'test_foo/test_changed.txt',
                'expected': '../shared/test_foo/expected/test_changed.txt',
                'obtained': '../shared/test_foo/obtained/test_changed.txt',
                'obtained_sha256': hashlib.sha256(b'new').hexdigest(),
            }
        ],
    }
    archive_path = pytester.path / 'artifacts.zip'
    with zipfile.ZipFile(archive_path, 'w') as archive:
        archive.writestr('run1/index-main.json', json.dumps(index))
        archive.writestr('shared/test_foo/expected/test_changed.txt', b'old')
        archive.writestr('shared/test_foo/obtained/test_changed.txt', b'new')
    result = pytester.runpytest('--regen-from=artifacts.zip')
    assert result.ret == pytest.ExitCode.OK
    assert (project / 'test_changed.txt').read_text() == 'new'
