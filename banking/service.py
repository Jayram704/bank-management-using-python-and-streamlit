from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from banking.storage import (
    Account,
    AccountStore,
    DuplicateAccountError,
)

MAX_TRANSACTION_AMOUNT = 10_000
PIN_ITERATIONS = 200_000


class BankingService:
    def __init__(self, store: AccountStore) -> None:
        self.store = store

    @staticmethod
    def _valid_pin(pin: str) -> bool:
        return re.fullmatch(r"[0-9]{4}", pin) is not None

    @staticmethod
    def _valid_email(email: str) -> bool:
        return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None

    @staticmethod
    def _hash_pin(pin: str, salt: str | None = None) -> tuple[str, str]:
        salt = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            pin.encode("utf-8"),
            bytes.fromhex(salt),
            PIN_ITERATIONS,
        )
        return salt, digest.hex()

    @classmethod
    def _matches_pin(cls, account: Account, pin: str) -> bool:
        _, digest = cls._hash_pin(pin, account.pin_salt)
        return hmac.compare_digest(digest, account.pin_hash)

    def get_account(self, account_no: str) -> Account | None:
        return self.store.get_account(account_no)

    def authenticate(self, account_no: str, pin: str) -> Account | None:
        account = self.store.get_account(account_no)
        if account is None or not self._matches_pin(account, pin):
            return None
        return account

    def create_account(self, name: str, age: int, email: str, pin: str) -> Account:
        name = name.strip()
        email = email.strip()
        if not name:
            raise ValueError("Enter your name.")
        if age < 18:
            raise ValueError("You must be at least 18 to open an account.")
        if not self._valid_email(email):
            raise ValueError("Enter a valid email address.")
        if not self._valid_pin(pin):
            raise ValueError("PIN must be exactly 4 digits.")

        salt, pin_hash = self._hash_pin(pin)
        for _ in range(5):
            account = Account(
                account_no=f"AC{secrets.token_hex(5).upper()}",
                name=name,
                age=age,
                email=email,
                pin_salt=salt,
                pin_hash=pin_hash,
                balance=0,
            )
            try:
                self.store.add_account(account)
            except DuplicateAccountError:
                continue
            return account
        raise RuntimeError("Could not generate a unique account number.")

    @staticmethod
    def _validate_amount(amount: int) -> None:
        if not isinstance(amount, int) or isinstance(amount, bool):
            raise ValueError("Amount must be a whole number.")
        if amount <= 0 or amount > MAX_TRANSACTION_AMOUNT:
            raise ValueError(
                f"Amount must be between 1 and {MAX_TRANSACTION_AMOUNT:,}."
            )

    def deposit(self, account_no: str, amount: int) -> Account:
        self._validate_amount(amount)
        return self.store.deposit(account_no, amount)

    def withdraw(self, account_no: str, amount: int) -> Account:
        self._validate_amount(amount)
        return self.store.withdraw(account_no, amount)

    def update_profile(
        self,
        account_no: str,
        name: str,
        email: str,
        new_pin: str = "",
    ) -> Account:
        name = name.strip()
        email = email.strip()
        if not name:
            raise ValueError("Enter your name.")
        if not self._valid_email(email):
            raise ValueError("Enter a valid email address.")
        if new_pin and not self._valid_pin(new_pin):
            raise ValueError("PIN must be exactly 4 digits.")

        account = self.store.get_account(account_no)
        if account is None:
            raise ValueError("This account no longer exists.")
        pin_credentials = (
            self._hash_pin(new_pin)
            if new_pin
            else (None, None)
        )
        return self.store.update_profile(
            account_no,
            name,
            email,
            *pin_credentials,
        )

    def close_account(self, account_no: str, pin: str) -> None:
        account = self.store.get_account(account_no)
        if account is None:
            raise ValueError("This account no longer exists.")
        if not self._matches_pin(account, pin):
            raise ValueError("Wrong PIN.")
        self.store.close_account(account)
