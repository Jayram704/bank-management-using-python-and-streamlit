from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True)
class Account:
    account_no: str
    name: str
    age: int
    email: str
    pin_salt: str
    pin_hash: str
    balance: int


class AccountNotFoundError(ValueError):
    pass


class DuplicateAccountError(ValueError):
    pass


class InsufficientBalanceError(ValueError):
    pass


class AccountStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    account_no TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    age INTEGER NOT NULL CHECK (age >= 18),
                    email TEXT NOT NULL,
                    pin_salt TEXT NOT NULL,
                    pin_hash TEXT NOT NULL,
                    balance INTEGER NOT NULL DEFAULT 0 CHECK (balance >= 0),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Account:
        return Account(
            account_no=row["account_no"],
            name=row["name"],
            age=row["age"],
            email=row["email"],
            pin_salt=row["pin_salt"],
            pin_hash=row["pin_hash"],
            balance=row["balance"],
        )

    def get_account(self, account_no: str) -> Account | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM accounts WHERE account_no = ?",
                (account_no,),
            ).fetchone()
        return self._from_row(row) if row else None

    def add_account(self, account: Account) -> None:
        try:
            with self._connection() as connection:
                connection.execute(
                    """
                    INSERT INTO accounts (
                        account_no, name, age, email, pin_salt, pin_hash, balance
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        account.account_no,
                        account.name,
                        account.age,
                        account.email,
                        account.pin_salt,
                        account.pin_hash,
                        account.balance,
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise DuplicateAccountError("Account number already exists.") from error

    def update_profile(
        self,
        account_no: str,
        name: str,
        email: str,
        pin_salt: str | None,
        pin_hash: str | None,
    ) -> Account:
        with self._connection() as connection:
            if pin_salt is None or pin_hash is None:
                cursor = connection.execute(
                    """
                    UPDATE accounts
                    SET name = ?, email = ?
                    WHERE account_no = ?
                    """,
                    (name, email, account_no),
                )
            else:
                cursor = connection.execute(
                    """
                    UPDATE accounts
                    SET name = ?, email = ?, pin_salt = ?, pin_hash = ?
                    WHERE account_no = ?
                    """,
                    (name, email, pin_salt, pin_hash, account_no),
                )
            if cursor.rowcount == 0:
                raise AccountNotFoundError("This account no longer exists.")
            row = connection.execute(
                "SELECT * FROM accounts WHERE account_no = ?",
                (account_no,),
            ).fetchone()
        return self._from_row(row)

    def deposit(self, account_no: str, amount: int) -> Account:
        with self._connection() as connection:
            cursor = connection.execute(
                "UPDATE accounts SET balance = balance + ? WHERE account_no = ?",
                (amount, account_no),
            )
            if cursor.rowcount == 0:
                raise AccountNotFoundError("This account no longer exists.")
            row = connection.execute(
                "SELECT * FROM accounts WHERE account_no = ?",
                (account_no,),
            ).fetchone()
        return self._from_row(row)

    def withdraw(self, account_no: str, amount: int) -> Account:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE accounts
                SET balance = balance - ?
                WHERE account_no = ? AND balance >= ?
                """,
                (amount, account_no, amount),
            )
            if cursor.rowcount == 0:
                exists = connection.execute(
                    "SELECT 1 FROM accounts WHERE account_no = ?",
                    (account_no,),
                ).fetchone()
                if exists:
                    raise InsufficientBalanceError("Insufficient balance.")
                raise AccountNotFoundError("This account no longer exists.")
            row = connection.execute(
                "SELECT * FROM accounts WHERE account_no = ?",
                (account_no,),
            ).fetchone()
        return self._from_row(row)

    def close_account(self, account: Account) -> None:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                DELETE FROM accounts
                WHERE account_no = ? AND balance = 0
                    AND pin_salt = ? AND pin_hash = ?
                """,
                (account.account_no, account.pin_salt, account.pin_hash),
            )
            if cursor.rowcount == 0:
                current = connection.execute(
                    "SELECT balance FROM accounts WHERE account_no = ?",
                    (account.account_no,),
                ).fetchone()
                if current is None:
                    raise AccountNotFoundError("This account no longer exists.")
                if current["balance"] > 0:
                    raise ValueError("Withdraw your balance before closing the account.")
                raise ValueError("Account details changed. Log in and try again.")
