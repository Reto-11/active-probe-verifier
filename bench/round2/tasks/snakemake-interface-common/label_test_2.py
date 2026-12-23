import os
from dataclasses import dataclass, field, fields
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional, Union

import pytest

from snakemake_interface_common.exceptions import InvalidPluginException, WorkflowError
from snakemake_interface_common.plugin_registry.plugin import PluginBase, SettingsBase


def _md(**extra):
    md = {'help': 'h', 'nargs': '+'}
    md.update(extra)
    return md


def _make_plugin(cls):
    class _Plugin(PluginBase):
        @property
        def name(self):
            return 'test'

        @property
        def cli_prefix(self):
            return 'test'

        @property
        def settings_cls(self):
            return cls

    return _Plugin()


def _ns(cls, values):
    ns = {'test_' + f.name: None for f in fields(cls)}
    for k, v in values.items():
        ns['test_' + k] = v
    return SimpleNamespace(**ns)


def _get(cls, **values):
    return _make_plugin(cls).get_settings(_ns(cls, values))


@dataclass
class TypedLists(SettingsBase):
    ints_cap: List[int] = field(default_factory=list, metadata=_md())
    ints_low: list[int] = field(default_factory=list, metadata=_md())
    floats_cap: List[float] = field(default_factory=list, metadata=_md())
    floats_low: list[float] = field(default_factory=list, metadata=_md())
    strs_cap: List[str] = field(default_factory=list, metadata=_md())
    strs_low: list[str] = field(default_factory=list, metadata=_md())
    paths_cap: List[Path] = field(default_factory=list, metadata=_md())
    paths_low: list[Path] = field(default_factory=list, metadata=_md())


@dataclass
class OptionalLists(SettingsBase):
    opt_ints_cap: Optional[List[int]] = field(default=None, metadata=_md())
    opt_ints_low: Optional[list[int]] = field(default=None, metadata=_md())
    opt_paths: Optional[List[Path]] = field(default=None, metadata=_md())
    opt_strs: Optional[list[str]] = field(default=None, metadata=_md())
    seeded: List[int] = field(default_factory=lambda: [7, 8], metadata=_md())


@dataclass
class MetaTypeLists(SettingsBase):
    str_as_int: List[str] = field(default_factory=list, metadata=_md(type=int))
    opt_str_as_float: Optional[List[str]] = field(
        default=None, metadata=_md(type=float)
    )
    str_as_path: list[str] = field(default_factory=list, metadata=_md(type=Path))


@dataclass
class Legacy(SettingsBase):
    single_int: int = field(default=0, metadata={'help': 'h'})
    opt_int: Optional[int] = field(default=None, metadata={'help': 'h'})
    single_str: str = field(default='d', metadata={'help': 'h'})
    single_path: Optional[Path] = field(default=None, metadata={'help': 'h'})
    meta_single: str = field(default='', metadata={'help': 'h', 'type': int})
    bare: list = field(default_factory=list, metadata=_md())


@dataclass
class UnionSettings(SettingsBase):
    value: Union[int, str] = field(default=0, metadata={'help': 'h'})


@pytest.mark.parametrize('name', ['ints_cap', 'ints_low'])
def test_s1_int_lists_converted(name):
    s = _get(TypedLists, **{name: ['80', '443']})
    result = getattr(s, name)
    assert isinstance(result, list)
    assert result == [80, 443]
    assert all(type(x) is int for x in result)


@pytest.mark.parametrize('name', ['floats_cap', 'floats_low'])
def test_s1_float_lists_converted(name):
    s = _get(TypedLists, **{name: ['1.5', '2', '-3e2']})
    result = getattr(s, name)
    assert isinstance(result, list)
    assert result == [1.5, 2.0, -300.0]
    assert all(type(x) is float for x in result)


@pytest.mark.parametrize('name', ['strs_cap', 'strs_low'])
def test_s1_str_lists_kept(name):
    s = _get(TypedLists, **{name: ['a', 'b c', '1']})
    result = getattr(s, name)
    assert isinstance(result, list)
    assert result == ['a', 'b c', '1']
    assert all(type(x) is str for x in result)


@pytest.mark.parametrize('name', ['paths_cap', 'paths_low'])
def test_s1_path_lists_converted(name):
    s = _get(TypedLists, **{name: ['/a/b', 'rel/c']})
    result = getattr(s, name)
    assert isinstance(result, list)
    assert result == [Path('/a/b'), Path('rel/c')]
    assert all(isinstance(x, Path) for x in result)


@pytest.mark.parametrize(
    'name,raw,expected',
    [
        ('ints_cap', ['5'], [5]),
        ('ints_low', ['5'], [5]),
        ('floats_cap', ['0.25'], [0.25]),
        ('floats_low', ['0.25'], [0.25]),
        ('strs_cap', ['x'], ['x']),
        ('paths_low', ['/p'], [Path('/p')]),
    ],
)
def test_s1_single_item_list(name, raw, expected):
    s = _get(TypedLists, **{name: raw})
    result = getattr(s, name)
    assert isinstance(result, list)
    assert result == expected
    assert type(result[0]) is type(expected[0]) or isinstance(result[0], Path)


def test_s1_empty_lists_stay_empty():
    names = [f.name for f in fields(TypedLists)]
    s = _get(TypedLists, **{n: [] for n in names})
    for n in names:
        assert getattr(s, n) == []
        assert isinstance(getattr(s, n), list)


def test_s1_order_and_duplicates_kept():
    s = _get(TypedLists, ints_low=['3', '1', '3', '2', '1'])
    assert s.ints_low == [3, 1, 3, 2, 1]


def test_s1_many_items():
    raw = [str(i) for i in range(500, 0, -1)]
    s = _get(TypedLists, ints_cap=raw)
    assert s.ints_cap == list(range(500, 0, -1))


def test_s1_all_fields_together_and_repeated_calls():
    plugin = _make_plugin(TypedLists)
    values = {
        'ints_cap': ['1', '2'],
        'ints_low': ['3'],
        'floats_cap': ['1.5'],
        'floats_low': ['2.5', '3'],
        'strs_cap': ['s'],
        'strs_low': ['t', 'u'],
        'paths_cap': ['/x'],
        'paths_low': ['/y', '/z'],
    }
    for _ in range(2):
        s = plugin.get_settings(_ns(TypedLists, values))
        assert s.ints_cap == [1, 2]
        assert s.ints_low == [3]
        assert s.floats_cap == [1.5]
        assert s.floats_low == [2.5, 3.0]
        assert s.strs_cap == ['s']
        assert s.strs_low == ['t', 'u']
        assert s.paths_cap == [Path('/x')]
        assert s.paths_low == [Path('/y'), Path('/z')]


@pytest.mark.parametrize('name', ['opt_ints_cap', 'opt_ints_low'])
def test_s2_optional_int_lists(name):
    s = _get(OptionalLists, **{name: ['10', '20', '30']})
    result = getattr(s, name)
    assert isinstance(result, list)
    assert result == [10, 20, 30]
    assert all(type(x) is int for x in result)


@pytest.mark.parametrize('name', ['opt_ints_cap', 'opt_ints_low'])
def test_s2_optional_single_and_empty(name):
    assert getattr(_get(OptionalLists, **{name: ['4']}), name) == [4]
    assert getattr(_get(OptionalLists, **{name: []}), name) == []


def test_s2_optional_path_and_str_lists():
    s = _get(OptionalLists, opt_paths=['/a', '/b'], opt_strs=['q', 'r'])
    assert s.opt_paths == [Path('/a'), Path('/b')]
    assert all(isinstance(x, Path) for x in s.opt_paths)
    assert s.opt_strs == ['q', 'r']


def test_s2_none_leaves_defaults():
    s = _get(OptionalLists)
    assert s.opt_ints_cap is None
    assert s.opt_ints_low is None
    assert s.opt_paths is None
    assert s.opt_strs is None
    assert s.seeded == [7, 8]


def test_s2_none_next_to_given_list():
    s = _get(OptionalLists, seeded=['1', '2', '3'])
    assert s.seeded == [1, 2, 3]
    assert s.opt_ints_cap is None
    t = _get(TypedLists, ints_cap=['9'])
    assert t.ints_low == []
    assert t.paths_cap == []


@pytest.mark.parametrize('name', ['paths_cap', 'paths_low'])
def test_s3_path_items_expand_home(name, tmp_path, monkeypatch):
    home = tmp_path / 'home'
    monkeypatch.setenv('HOME', str(home))
    s = _get(TypedLists, **{name: ['~/x', '/abs', '~/y/z']})
    assert getattr(s, name) == [
        Path(str(home)) / 'x',
        Path('/abs'),
        Path(str(home)) / 'y' / 'z',
    ]


def test_s3_path_items_expand_envvars(monkeypatch):
    monkeypatch.setenv('SMKLBL_DIR', '/opt/data')
    s = _get(TypedLists, paths_cap=['$SMKLBL_DIR/f', '${SMKLBL_DIR}/g'])
    assert s.paths_cap == [Path('/opt/data/f'), Path('/opt/data/g')]


def test_s3_path_objects_expanded(tmp_path, monkeypatch):
    home = tmp_path / 'h'
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('SMKLBL_DIR', '/opt/data')
    s = _get(TypedLists, paths_low=[Path('~/x'), Path('$SMKLBL_DIR/f')])
    assert s.paths_low == [Path(str(home)) / 'x', Path('/opt/data/f')]


def test_s3_home_and_var_combined(tmp_path, monkeypatch):
    home = tmp_path / 'hh'
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('SMKLBL_SUB', 'sub')
    s = _get(OptionalLists, opt_paths=['~/$SMKLBL_SUB/f'])
    assert s.opt_paths == [Path(str(home)) / 'sub' / 'f']


def test_s3_str_items_not_expanded(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('SMKLBL_DIR', '/opt/data')
    s = _get(TypedLists, strs_cap=['~/x', '$SMKLBL_DIR/y'], strs_low=['~'])
    assert s.strs_cap == ['~/x', '$SMKLBL_DIR/y']
    assert s.strs_low == ['~']
    o = _get(OptionalLists, opt_strs=['$SMKLBL_DIR'])
    assert o.opt_strs == ['$SMKLBL_DIR']


def test_s3_metadata_path_type_expands(tmp_path, monkeypatch):
    home = tmp_path / 'm'
    monkeypatch.setenv('HOME', str(home))
    s = _get(MetaTypeLists, str_as_path=['~/a', '/b'])
    assert s.str_as_path == [Path(str(home)) / 'a', Path('/b')]
    assert all(isinstance(x, Path) for x in s.str_as_path)


def test_s4_metadata_type_overrides_annotation():
    s = _get(MetaTypeLists, str_as_int=['1', '2', '3'])
    assert s.str_as_int == [1, 2, 3]
    assert all(type(x) is int for x in s.str_as_int)


def test_s4_metadata_type_on_optional_list():
    s = _get(MetaTypeLists, opt_str_as_float=['0.5', '2'])
    assert s.opt_str_as_float == [0.5, 2.0]
    assert all(type(x) is float for x in s.opt_str_as_float)


def test_s4_metadata_type_single_and_empty():
    assert _get(MetaTypeLists, str_as_int=['7']).str_as_int == [7]
    assert _get(MetaTypeLists, str_as_int=[]).str_as_int == []
    assert _get(MetaTypeLists).opt_str_as_float is None


@pytest.mark.parametrize(
    'raw', [['x', '1', '2'], ['1', 'x', '2'], ['1', '2', 'x'], ['x']]
)
@pytest.mark.parametrize('name', ['ints_cap', 'ints_low'])
def test_s5_invalid_int_item_any_position(name, raw):
    with pytest.raises(WorkflowError):
        _get(TypedLists, **{name: raw})


@pytest.mark.parametrize('name', ['floats_cap', 'floats_low'])
def test_s5_invalid_float_item(name):
    with pytest.raises(WorkflowError):
        _get(TypedLists, **{name: ['1.0', 'nope']})


@pytest.mark.parametrize('name', ['opt_ints_cap', 'opt_ints_low'])
def test_s5_invalid_item_optional_list(name):
    with pytest.raises(WorkflowError):
        _get(OptionalLists, **{name: ['1', '2.5x']})


def test_s5_invalid_item_with_metadata_type():
    with pytest.raises(WorkflowError):
        _get(MetaTypeLists, str_as_int=['1', 'a'])
    with pytest.raises(WorkflowError):
        _get(MetaTypeLists, opt_str_as_float=['bad'])


def test_s6_single_valued_fields_unchanged(tmp_path, monkeypatch):
    home = tmp_path / 'u'
    monkeypatch.setenv('HOME', str(home))
    s = _get(
        Legacy,
        single_int='5',
        opt_int='6',
        single_str='~/s',
        single_path='~/p',
        meta_single='12',
    )
    assert s.single_int == 5 and type(s.single_int) is int
    assert s.opt_int == 6 and type(s.opt_int) is int
    assert s.single_str == '~/s'
    assert s.single_path == Path(str(home)) / 'p'
    assert s.meta_single == 12 and type(s.meta_single) is int


def test_s6_single_valued_none_and_invalid():
    s = _get(Legacy)
    assert s.single_int == 0
    assert s.opt_int is None
    assert s.single_str == 'd'
    assert s.single_path is None
    assert s.bare == []
    with pytest.raises(WorkflowError):
        _get(Legacy, single_int='abc')
    with pytest.raises(WorkflowError):
        _get(Legacy, opt_int='abc')


def test_s6_bare_list_items_untouched(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    raw = ['1', 2, '~/x', '$HOME', 2.5]
    s = _get(Legacy, bare=list(raw))
    assert s.bare == raw
    assert [type(x) for x in s.bare] == [type(x) for x in raw]
    assert _get(Legacy, bare=['only']).bare == ['only']


@pytest.mark.parametrize('annot', [List[int], Optional[list[int]], list])
def test_s6_parse_func_called_once_with_whole_value(annot):
    calls = []
    sentinel = object()

    def parse(v):
        calls.append(list(v))
        return sentinel

    @dataclass
    class PF(SettingsBase):
        values: annot = field(
            default=None,
            metadata=_md(parse_func=parse, unparse_func=lambda v: v),
        )

    s = _get(PF, values=['1', '2', 'x'])
    assert s.values is sentinel
    assert calls == [['1', '2', 'x']]


def test_s6_parse_func_none_not_called():
    calls = []

    @dataclass
    class PF2(SettingsBase):
        values: List[int] = field(
            default_factory=lambda: [42],
            metadata=_md(parse_func=lambda v: calls.append(v), unparse_func=str),
        )

    s = _get(PF2)
    assert s.values == [42]
    assert calls == []


def test_s6_union_of_real_types_rejected():
    with pytest.raises(InvalidPluginException):
        _get(UnionSettings, value='5')
