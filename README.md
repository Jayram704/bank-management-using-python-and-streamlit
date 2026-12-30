# Bank Management using Python and Streamlit

A small Streamlit demo with a separate service layer and SQLite-backed account storage.

## Project layout

- app.py contains the Streamlit interface.
- banking/service.py validates input and implements account operations.
- banking/storage.py owns SQLite schema and transactional persistence.
- tests/ covers account operations, validation, and concurrent withdrawals.

## Run locally

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

By default, the app creates banking.sqlite3 beside app.py. Set BANK_DATABASE_PATH to use another local database file:

```powershell
$env:BANK_DATABASE_PATH = "C:\path\to\banking.sqlite3"
streamlit run app.py
```

Run the test suite with Python's standard library:

```powershell
python -m unittest discover -s tests -v
```

## Data and security

PINs are stored as salted PBKDF2 hashes. SQLite updates use transactions, and withdrawals check the balance in the same update that subtracts funds. Local database and legacy JSON files are ignored by Git.

Existing data.json files are not imported automatically; the app leaves them untouched and starts with its SQLite database. Back up any local data before changing application versions.

This project is for learning and demonstration only. It is not suitable for real banking or storing real financial information.
