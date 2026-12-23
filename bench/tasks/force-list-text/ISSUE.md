# Text parsed with force_list=True does not survive unparse

`parse(xml, force_list=True)` also wraps an element's text in a list. `unparse`
then writes the list itself into the document:

    d = xmltodict.parse('<item id="1">Tea &amp; coffee</item>', force_list=True)
    # {'item': [{'@id': '1', '#text': ['Tea & coffee']}]}
    xmltodict.unparse(d, full_document=False)
    # <item id="1">['Tea &amp; coffee']</item>

`unparse` should turn such a dictionary back into the XML it came from, at any
depth and with any `cdata_key`. The text is still checked and escaped like any
other text. Text that is not wrapped in a list is written as before.
