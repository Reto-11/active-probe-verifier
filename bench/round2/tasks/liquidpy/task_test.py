from liquid import Liquid


class User:
    name = "ann"


def test_attr_hides_dunder_class_in_sandbox():
    tpl = Liquid(
        "{{ '' | attr('__class__') }}",
        from_file=False,
        mode="standard",
        sandboxed=True,
    )
    assert tpl.render() == "None"


def test_attr_still_reads_public_attribute_in_sandbox():
    tpl = Liquid(
        "{{ user | attr('name') }}",
        from_file=False,
        mode="standard",
        sandboxed=True,
    )
    assert tpl.render(user=User()) == "ann"
