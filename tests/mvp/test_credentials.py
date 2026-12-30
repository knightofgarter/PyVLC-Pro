from pyvlc_pro.core.credentials import Credentials, SERVICE, ACCOUNT
from unittest.mock import Mock
import pytest


def test_keychain_round_trip():
    store = {}
    vault = Mock(
        get_password=lambda s, a: store.get((s, a)),
        set_password=lambda s, a, v: store.update({(s, a): v}),
        delete_password=lambda s, a: store.pop((s, a)),
    )
    Credentials(vault).save(" sample ")
    assert store == {(SERVICE, ACCOUNT): "sample"}
    assert Credentials(vault).read() == "sample"
    Credentials(vault).save("")
    assert not Credentials(vault).read()
    Credentials(vault).save("")


def test_denied_write():
    vault = Mock()
    vault.set_password.side_effect = PermissionError
    with pytest.raises(PermissionError):
        Credentials(vault).save("sample")
    vault.delete_password.assert_not_called()
