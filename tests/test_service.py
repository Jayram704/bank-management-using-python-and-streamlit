from concurrent.futures import ThreadPoolExecutor
import tempfile
import unittest
from pathlib import Path

from banking import AccountStore, BankingService
from banking.storage import InsufficientBalanceError


class BankingServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        store = AccountStore(Path(self.temp_dir.name) / "test.sqlite3")
        self.service = BankingService(store)
        self.account = self.service.create_account(
            "Aman",
            21,
            "aman@example.com",
            "1234",
        )

    def test_account_creation_stores_a_hashed_pin(self) -> None:
        saved = self.service.get_account(self.account.account_no)

        self.assertIsNotNone(saved)
        self.assertNotEqual(saved.pin_hash, "1234")
        self.assertNotEqual(saved.pin_salt, "")
        self.assertEqual(saved.balance, 0)

    def test_authentication_rejects_an_incorrect_pin(self) -> None:
        self.assertIsNone(self.service.authenticate(self.account.account_no, "0000"))
        self.assertIsNotNone(self.service.authenticate(self.account.account_no, "1234"))

    def test_deposit_and_withdraw_update_balance(self) -> None:
        self.service.deposit(self.account.account_no, 700)
        updated = self.service.withdraw(self.account.account_no, 200)

        self.assertEqual(updated.balance, 500)

    def test_withdrawal_cannot_make_balance_negative(self) -> None:
        with self.assertRaisesRegex(ValueError, "Insufficient balance"):
            self.service.withdraw(self.account.account_no, 1)

        self.assertEqual(
            self.service.get_account(self.account.account_no).balance,
            0,
        )

    def test_concurrent_withdrawals_cannot_overdraw_account(self) -> None:
        self.service.deposit(self.account.account_no, 100)

        def withdraw_once() -> bool:
            try:
                self.service.withdraw(self.account.account_no, 30)
            except InsufficientBalanceError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: withdraw_once(), range(8)))

        self.assertEqual(sum(results), 3)
        self.assertEqual(
            self.service.get_account(self.account.account_no).balance,
            10,
        )

    def test_invalid_transactions_are_rejected(self) -> None:
        for amount in (0, -1, 10_001, 1.5, True):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    self.service.deposit(self.account.account_no, amount)

    def test_profile_update_rotates_pin(self) -> None:
        updated = self.service.update_profile(
            self.account.account_no,
            " Aman Updated ",
            "new@example.com",
            "9876",
        )

        self.assertEqual(updated.name, "Aman Updated")
        self.assertIsNone(self.service.authenticate(self.account.account_no, "1234"))
        self.assertIsNotNone(self.service.authenticate(self.account.account_no, "9876"))

    def test_account_cannot_close_with_a_balance(self) -> None:
        self.service.deposit(self.account.account_no, 1)

        with self.assertRaisesRegex(ValueError, "Withdraw your balance"):
            self.service.close_account(self.account.account_no, "1234")

    def test_zero_balance_account_can_be_closed(self) -> None:
        self.service.close_account(self.account.account_no, "1234")

        self.assertIsNone(self.service.get_account(self.account.account_no))

    def test_account_data_survives_store_recreation(self) -> None:
        reopened = BankingService(
            AccountStore(Path(self.temp_dir.name) / "test.sqlite3")
        )

        self.assertIsNotNone(
            reopened.authenticate(self.account.account_no, "1234")
        )


if __name__ == "__main__":
    unittest.main()
