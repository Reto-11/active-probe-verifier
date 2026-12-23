# from_html() fails on a table with a short row

`prettytable.from_html()` pads rows that have fewer cells than the widest row of
the table with `-`, but it pads too little:

    from_html("<table><tr><th>a</th><th>b</th></tr><tr><td>1</td></tr></table>")
    # ValueError: Row has incorrect number of values, (actual) 1!=2 (expected)

Every row that is too short, by any number of cells, should be padded with `-`
at its end up to the width of the table. That includes the header row, rows with
`colspan`, and rows that come before the widest row. Full rows stay as they are.
