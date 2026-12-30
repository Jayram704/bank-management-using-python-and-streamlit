import html
import os
import sqlite3
from pathlib import Path

import streamlit as st

from banking import AccountStore, BankingService
from banking.service import MAX_TRANSACTION_AMOUNT

DATABASE_PATH = Path(
    os.environ.get(
        "BANK_DATABASE_PATH",
        str(Path(__file__).with_name("banking.sqlite3")),
    )
)


@st.cache_resource
def get_service() -> BankingService:
    return BankingService(AccountStore(DATABASE_PATH))


def run_operation(operation, success_message: str) -> None:
    try:
        operation()
    except ValueError as error:
        st.error(str(error))
    except (OSError, sqlite3.Error) as error:
        st.error(f"Database operation failed: {error}")
    else:
        st.session_state.flash = success_message
        st.rerun()


STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@400;600;700&display=swap');
h1, h2, h3, .hero, .card {font-family: 'Sora', sans-serif;}
.block-container {max-width: 680px; padding-top: 3.5rem;}
.hero {border-bottom: 4px solid #d9a520; padding-bottom: .8rem; margin-bottom: 1.2rem;}
.hero b {display: block; font-size: 2.2rem;}
.hero span {opacity: .7;}
.card {background: #0b4f4a; color: #fff; border-radius: 18px; padding: 1.5rem;
       border-top: 8px solid #d9a520; margin-bottom: 1.2rem;}
.card .money {font-size: 2.6rem; font-weight: 700; margin: .4rem 0 1.2rem;}
.card .row {display: flex; justify-content: space-between; flex-wrap: wrap; gap: .5rem;}
[data-testid="stForm"] {border-radius: 14px; padding: 1.5rem;}
[data-testid="stFormSubmitButton"] button {width: 100%; background: #0f766e;
       color: #fff; border: 0; font-weight: 600; min-height: 2.8rem;}
[data-testid="stFormSubmitButton"] button:hover {background: #115e59; color: #fff;}
button[data-baseweb="tab"] {flex: 1;}
</style>
"""

st.set_page_config(page_title="My Bank", page_icon="🏦")
st.markdown(STYLE, unsafe_allow_html=True)
st.markdown(
    '<div class="hero"><b>🏦 My Bank</b>'
    "<span>Your money, simple and safe to manage.</span></div>",
    unsafe_allow_html=True,
)

try:
    banking_service = get_service()
    account_no = st.session_state.get("account")
    user = banking_service.get_account(account_no) if account_no else None
except (OSError, sqlite3.Error) as error:
    st.error(f"Could not open {DATABASE_PATH.name}: {error}")
    st.stop()

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

if user is None:
    login_tab, signup_tab = st.tabs(["Log in", "Open an account"])

    with login_tab, st.form("login"):
        account_no = st.text_input("Account number").strip()
        pin = st.text_input("PIN", type="password", max_chars=4)
        if st.form_submit_button("Log in"):
            account = banking_service.authenticate(account_no, pin)
            if account is not None:
                st.session_state.account = account.account_no
                st.rerun()
            st.error("Invalid account number or PIN.")

    with signup_tab, st.form("signup"):
        name = st.text_input("Name")
        age = st.number_input("Age", min_value=1, max_value=120, value=18)
        email = st.text_input("Email")
        pin = st.text_input("Choose a 4-digit PIN", type="password", max_chars=4)
        if st.form_submit_button("Open account"):
            try:
                account = banking_service.create_account(name, age, email, pin)
                st.success("Account created. Note down your account number:")
                st.code(account.account_no)
            except ValueError as error:
                st.error(str(error))

else:
    st.markdown(
        f"""<div class="card">
<div>Available balance</div>
<div class="money">₹{user.balance:,}</div>
<div class="row"><span>{html.escape(user.name)}</span>
<span>{html.escape(user.account_no)}</span></div>
</div>""",
        unsafe_allow_html=True,
    )
    if st.button("Log out"):
        del st.session_state.account
        st.rerun()

    deposit_tab, withdraw_tab, profile_tab, close_tab = st.tabs(
        ["➕ Deposit", "➖ Withdraw", "👤 My details", "🗑️ Close"]
    )

    with deposit_tab, st.form("deposit", clear_on_submit=True):
        amount = st.number_input(
            "Amount (₹)",
            min_value=1,
            max_value=MAX_TRANSACTION_AMOUNT,
            value=100,
        )
        if st.form_submit_button("Deposit"):
            run_operation(
                lambda: banking_service.deposit(user.account_no, amount),
                f"Deposited ₹{amount:,}.",
            )

    with withdraw_tab, st.form("withdraw", clear_on_submit=True):
        amount = st.number_input(
            "Amount (₹)",
            min_value=1,
            max_value=MAX_TRANSACTION_AMOUNT,
            value=100,
        )
        if st.form_submit_button("Withdraw"):
            run_operation(
                lambda: banking_service.withdraw(user.account_no, amount),
                f"Withdrew ₹{amount:,}.",
            )

    with profile_tab, st.form("profile"):
        st.write(f"Age: {user.age}")
        name = st.text_input("Name", user.name)
        email = st.text_input("Email", user.email)
        pin = st.text_input(
            "New PIN (leave blank to keep current)",
            type="password",
            max_chars=4,
        )
        if st.form_submit_button("Save changes"):
            run_operation(
                lambda: banking_service.update_profile(
                    user.account_no,
                    name,
                    email,
                    pin,
                ),
                "Details saved.",
            )

    with close_tab, st.form("close"):
        st.warning("Closing an account is permanent.")
        pin = st.text_input(
            "Enter your PIN to confirm",
            type="password",
            max_chars=4,
        )
        if st.form_submit_button("Close account"):
            run_operation(
                lambda: banking_service.close_account(user.account_no, pin),
                "Account closed.",
            )
