from telegramify_markdown.rich import richify, split_rich


def test_s6_fitting_message_with_space_between_formulas_is_unchanged():
    for md in ['$$a$$ $$b$$', '$$a$$ $$b$$\n\n```python\nprint(1)\n```']:
        message = richify(md)
        for limit in (len(message.html.encode('utf-8')), 32768):
            parts = split_rich(message, byte_limit=limit)
            assert [part.html for part in parts] == [message.html]
