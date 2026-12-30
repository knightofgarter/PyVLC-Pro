"""TMDB credentials. Never select a fallback keyring backend."""

from typing import Protocol, cast
import sys

SERVICE = "PyVLC Pro · TMDB"
ACCOUNT = "API Read Access Token"


class Vault(Protocol):
    def get_password(self, service: str, username: str) -> str | None: ...
    def set_password(self, service: str, username: str, password: str) -> None: ...
    def delete_password(self, service: str, username: str) -> None: ...


class Credentials:
    def __init__(self, vault: Vault | None = None) -> None:
        self.vault = vault

    def backend(self) -> Vault:
        if self.vault is None:
            from keyring.backends.macOS import Keyring

            self.vault = cast(type[Vault], Keyring)()
        return self.vault

    def read(self) -> str:
        return (self.backend().get_password(SERVICE, ACCOUNT) or "").strip()

    def save(self, value: str) -> None:
        token = value.strip()
        if token:
            self.backend().set_password(SERVICE, ACCOUNT, token)
        elif self.read():
            self.backend().delete_password(SERVICE, ACCOUNT)


MACOS = sys.platform == "darwin"
