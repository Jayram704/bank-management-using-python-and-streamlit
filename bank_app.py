"""Simple bank app.  Run with:  streamlit run bank_app.py"""
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import threading
from pathlib import Path

import streamlit as st

DB = Path(__file__).with_name("data.json")
LIMIT = 10_000  # maximum amount per transaction


# ---------- storage and security ----------
@st.cache_resource
def db_lock():
    return threading.Lock()  # stops two sessions writing at the same time


def save(data):
    tmp = DB.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=4))
    os.replace(tmp, DB)  # a crash cannot leave a half-written file


def hash_pin(pin, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 200_000)
    return {"salt": salt, "pin_hash": digest.hex()}


def load():
    if not DB.exists():
        return []
    data = json.loads(DB.read_text())  # a damaged file raises and is never overwritten
    old = [u for u in data if "pin" in u]
    for user in old:  # convert plain-text PINs from the old program
        user.update(hash_pin(user.pop("pin")))
    if old:
        save(data)
    return data


def find(data, account_no):
    return next((u for u in data if u["accountNo"] == account_no), None)


def check_pin(user, pin):
    return hmac.compare_digest(hash_pin(pin, user["salt"])["pin_hash"], user["pin_hash"])


def valid_pin(pin):
    return re.fullmatch(r"[0-9]{4}", pin) is not None


def valid_email(email):
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None


# ---------- bank operations ----------
def create_account(name, age, email, pin):
    if not name.strip():
        raise ValueError("Enter your name.")
    if age < 18:
        raise ValueError("You must be at least 18 to open an account.")
    if not valid_email(email):
        raise ValueError("Enter a valid email address.")
    if not valid_pin(pin):
        raise ValueError("PIN must be exactly 4 digits.")
    with db_lock():
        data = load()
        number = None
        while number is None or find(data, number):
            number = f"AC{secrets.randbelow(10**8):08d}"
        data.append({"name": name.strip(), "age": age, "email": email,
                     "accountNo": number, "balance": 0, **hash_pin(pin)})
        save(data)
    return number


def change(account_no, action):
    """Load the data, apply one change to one account, then save."""
    with db_lock():
        data = load()
        user = find(data, account_no)
        if user is None:
            raise ValueError("This account no longer exists.")
        action(data, user)
        save(data)


def deposit(amount):
    def action(data, user):
        user["balance"] += amount
    return action


def withdraw(amount):
    def action(data, user):
        if amount > user["balance"]:
            raise ValueError("Insufficient balance.")
        user["balance"] -= amount
    return action


def update(name, email, pin):
    def action(data, user):
        if not name.strip() or not valid_email(email):
            raise ValueError("Enter a name and a valid email address.")
        if pin and not valid_pin(pin):
            raise ValueError("PIN must be exactly 4 digits.")
        user.update(name=name.strip(), email=email)
        if pin:
            user.update(hash_pin(pin))
    return action


def close(pin):
    def action(data, user):
        if not check_pin(user, pin):
            raise ValueError("Wrong PIN.")
        if user["balance"] > 0:
            raise ValueError("Withdraw your balance before closing the account.")
        data.remove(user)
    return action


def run(action, message):
    try:
        change(st.session_state.account, action)
    except ValueError as err:
        st.error(str(err))
    else:
        st.session_state.flash = message
        st.rerun()


# ---------- user interface ----------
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
st.markdown('<div class="hero"><b>🏦 My Bank</b><span>Your money, simple and safe to manage.</span></div>',
            unsafe_allow_html=True)

try:
    with db_lock():
        accounts = load()
except (json.JSONDecodeError, OSError) as err:
    st.error(f"Could not read {DB.name}: {err}")
    st.stop()

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

user = find(accounts, st.session_state.get("account"))

if user is None:
    login_tab, signup_tab = st.tabs(["Log in", "Open an account"])

    with login_tab, st.form("login"):
        number = st.text_input("Account number").strip()
        pin = st.text_input("PIN", type="password", max_chars=4)
        if st.form_submit_button("Log in"):
            found = find(accounts, number)
            if found and check_pin(found, pin):
                st.session_state.account = number
                st.rerun()
            st.error("Invalid account number or PIN.")

    with signup_tab, st.form("signup"):
        name = st.text_input("Name")
        age = st.number_input("Age", min_value=1, max_value=120, value=18)
        email = st.text_input("Email")
        pin = st.text_input("Choose a 4-digit PIN", type="password", max_chars=4)
        if st.form_submit_button("Open account"):
            try:
                number = create_account(name, age, email, pin)
                st.success("Account created. Note down your account number:")
                st.code(number)
            except ValueError as err:
                st.error(str(err))

else:
    st.markdown(f"""<div class="card">
<div>Available balance</div>
<div class="money">₹{user['balance']:,}</div>
<div class="row"><span>{html.escape(user['name'])}</span><span>{html.escape(user['accountNo'])}</span></div>
</div>""", unsafe_allow_html=True)
    if st.button("Log out"):
        del st.session_state.account
        st.rerun()

    dep, wd, profile, remove = st.tabs(["➕ Deposit", "➖ Withdraw", "👤 My details", "🗑️ Close"])

    with dep, st.form("deposit", clear_on_submit=True):
        amount = st.number_input("Amount (₹)", min_value=1, max_value=LIMIT, value=100)
        if st.form_submit_button("Deposit"):
            run(deposit(amount), f"Deposited ₹{amount:,}.")

    with wd, st.form("withdraw", clear_on_submit=True):
        amount = st.number_input("Amount (₹)", min_value=1, max_value=LIMIT, value=100)
        if st.form_submit_button("Withdraw"):
            run(withdraw(amount), f"Withdrew ₹{amount:,}.")

    with profile, st.form("profile"):
        st.write(f"Age: {user['age']}")
        name = st.text_input("Name", user["name"])
        email = st.text_input("Email", user["email"])
        pin = st.text_input("New PIN (leave blank to keep current)", type="password", max_chars=4)
        if st.form_submit_button("Save changes"):
            run(update(name, email, pin), "Details saved.")

    with remove, st.form("close"):
        st.warning("Closing an account is permanent.")
        pin = st.text_input("Enter your PIN to confirm", type="password", max_chars=4)
        if st.form_submit_button("Close account"):
            run(close(pin), "Account closed.")
