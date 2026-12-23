from telegramify_markdown.rich import richify, split_rich


def test_s6_fitting_message_after_display_math_is_unchanged():
    md = '$$x$$\n' + '\n'.join('line %d' % i for i in range(400))
    message = richify(md)
    assert len(message.html.encode('utf-8')) < 32768
    parts = split_rich(message)
    assert [part.html for part in parts] == [message.html]
