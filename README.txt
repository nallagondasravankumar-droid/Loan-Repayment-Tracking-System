LOAN REPAYMENT TRACKING SYSTEM
Flask + SQLite academic project

FEATURES
- Register borrower and lender details with principal, annual interest rate, tenure and start date.
- Generate a monthly reducing-balance EMI schedule.
- View principal, interest, installment status and outstanding scheduled balance.
- Record full or partial installment payments with date, mode and optional reference.
- Automatically mark unpaid past-due installments as overdue when a loan is opened.
- View payment history and repayment progress on the dashboard.
- Store project data locally in SQLite (loan_tracker.db).

REQUIREMENTS
- Python 3.9 or newer
- Flask (installed from requirements.txt)

RUN ON WINDOWS
1. Extract this ZIP.
2. Open the extracted folder in File Explorer.
3. Double-click run_windows.bat.
4. Open http://127.0.0.1:5000 in a browser.

RUN ON MAC / LINUX
1. Extract this ZIP and open a terminal in the folder.
2. Run: chmod +x run_mac_linux.sh
3. Run: ./run_mac_linux.sh
4. Open http://127.0.0.1:5000 in a browser.

MANUAL RUN
python -m venv .venv
Activate the virtual environment, then:
pip install -r requirements.txt
python app.py

IMPORTANT NOTES
- This is a local educational prototype, not a bank service or payment processor.
- Payments entered here are tracking records only; the application does not verify bank transfers or move money.
- The schedule uses a fixed annual nominal rate divided by 12 and a standard monthly reducing-balance EMI formula.
- Actual lender schedules can differ because of fees, rate changes, contractual conventions, rounding and payment dates.
- Data is stored in loan_tracker.db in this folder. Back up this file if you need to preserve local records.
- Before deployment, change app.secret_key, turn off Flask debug mode, add authentication/authorization, CSRF protection, backups and secure hosting.
