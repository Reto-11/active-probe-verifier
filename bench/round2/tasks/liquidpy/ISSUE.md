# Property filters expose private attributes in a sandboxed template

I render untrusted templates with `sandboxed=True` in the default (standard) mode. The property filters `attr`, `map` (also available as `liquid_map`) and `where` still give the template access to attributes that the sandbox is supposed to refuse.

```python
from liquid import Liquid

class User:
    name = "ann"
    _token = 42

tpl = Liquid("{{ user | attr('_token') }}", from_file=False, sandboxed=True)
print(tpl.render(user=User()))   # 42

tpl = Liquid("{{ '' | attr('__class__') }}", from_file=False, sandboxed=True)
print(tpl.render())              # <class 'str'>
```

Both should print `None`.

## Expected behaviour

When the template runs in a sandboxed environment, these filters must only read an attribute if that environment's own security policy allows it for that object. This applies whether the sandbox comes from `sandboxed=True` or from a jinja2 sandboxed environment passed as `env`. If I pass a subclass that overrides `is_safe_attribute`, its decision is the one that counts, whether it is stricter or more permissive than jinja2's default.

A refused attribute must behave exactly like an attribute that does not exist. Rendering does not fail, `attr` gives `None`, `map` gives `None` in that item's position, and `where` compares the requested value with `None`.

The policy is about attributes only. These filters look up an item (a mapping key or a sequence index) first and fall back to an attribute, and item lookup must keep working in a sandbox as it does today, whatever the key is called. Allowed attributes must still be returned, and missing keys, attributes and out-of-range indexes must still give `None`.

Without a sandbox nothing should change: private attributes remain readable through these filters.
