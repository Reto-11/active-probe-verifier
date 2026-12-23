from unittest.mock import MagicMock

import pytest

from k8s_agent_sandbox.files.filesystem import Filesystem


def test_delete_double_slash_is_refused_as_sandbox_root():
    connector = MagicMock()
    connector.is_sandboxd.return_value = True
    fs = Filesystem(connector, None, "test")

    with pytest.raises(ValueError):
        fs.delete("//", recursive=True)

    connector.send_request.assert_not_called()
