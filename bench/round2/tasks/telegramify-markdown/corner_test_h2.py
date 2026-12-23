from telegramify_markdown.rich import richify, split_rich


def test_s6_text_after_formula_that_fits_is_one_message():
    md = '$$x$$\n' + '\n'.join('line %d of the explanation' % i for i in range(600))
    message = richify(md)
    assert len(message.html.encode('utf-8')) <= 32768
    parts = split_rich(message)
    assert len(parts) == 1
    assert parts[0].html == message.html
