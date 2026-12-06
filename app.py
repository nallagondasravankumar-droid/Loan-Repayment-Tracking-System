from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import sqlite3
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, url_for

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "loan_tracker.db"
app = Flask(__name__)
app.secret_key = "change-this-development-secret"

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def emi_amount(principal, annual_rate, months):
    p = Decimal(str(principal))
    monthly_rate = Decimal(str(annual_rate)) / Decimal("1200")
    if monthly_rate == 0:
        return money(p / months)
    factor = (Decimal("1") + monthly_rate) ** months
    return money(p * monthly_rate * factor / (factor - Decimal("1")))

def build_schedule(principal, annual_rate, months):
    p = Decimal(str(principal))
    rate = Decimal(str(annual_rate)) / Decimal("1200")
    emi = emi_amount(p, annual_rate, months)
    balance = p
    rows = []
    for number in range(1, months + 1):
        interest = money(balance * rate)
        principal_part = money(emi - interest)
        if number == months or principal_part > balance:
            principal_part = money(balance)
            installment = money(principal_part + interest)
        else:
            installment = emi
        balance = max(Decimal("0.00"), money(balance - principal_part))
        rows.append((number, installment, principal_part, interest, balance))
    return rows

def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS loans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            borrower TEXT NOT NULL,
            lender TEXT NOT NULL,
            principal REAL NOT NULL,
            annual_rate REAL NOT NULL,
            tenure_months INTEGER NOT NULL,
            start_date TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS installments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_id INTEGER NOT NULL REFERENCES loans(id) ON DELETE CASCADE,
            installment_no INTEGER NOT NULL,
            due_date TEXT NOT NULL,
            amount REAL NOT NULL,
            principal_part REAL NOT NULL,
            interest_part REAL NOT NULL,
            balance REAL NOT NULL,
            paid_amount REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'Pending',
            UNIQUE(loan_id, installment_no)
        );
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            installment_id INTEGER NOT NULL REFERENCES installments(id) ON DELETE CASCADE,
            payment_date TEXT NOT NULL,
            amount REAL NOT NULL,
            mode TEXT NOT NULL,
            reference TEXT
        );
        """)

def refresh_overdue(conn, loan_id):
    today = date.today().isoformat()
    conn.execute("""
        UPDATE installments SET status='Overdue'
        WHERE loan_id=? AND status IN ('Pending','Partially Paid')
          AND due_date < ? AND paid_amount < amount
    """, (loan_id, today))

@app.route("/")
def index():
    with db() as conn:
        loan_rows = conn.execute("""
            SELECT l.*,
              COALESCE((SELECT SUM(p.amount) FROM payments p
                JOIN installments i ON i.id=p.installment_id WHERE i.loan_id=l.id),0) AS total_paid,
              COALESCE((SELECT SUM(i.amount-i.paid_amount) FROM installments i
                WHERE i.loan_id=l.id),0) AS remaining,
              (SELECT MIN(due_date) FROM installments i
                WHERE i.loan_id=l.id AND i.paid_amount < i.amount) AS next_due
            FROM loans l ORDER BY l.id DESC
        """).fetchall()
    return render_template("index.html", loans=loan_rows, today=date.today().isoformat())

@app.route("/loan/new", methods=["GET", "POST"])
def new_loan():
    if request.method == "POST":
        try:
            borrower = request.form["borrower"].strip()
            lender = request.form["lender"].strip()
            principal = money(request.form["principal"])
            rate = Decimal(request.form["rate"])
            months = int(request.form["months"])
            start = date.fromisoformat(request.form["start_date"])
            if not borrower or not lender:
                raise ValueError("Borrower and lender names are required.")
            if principal <= 0 or rate < 0 or months < 1 or months > 600:
                raise ValueError("Enter a positive principal, non-negative rate and tenure from 1 to 600 months.")
            schedule = build_schedule(principal, rate, months)
            with db() as conn:
                cur = conn.execute("""INSERT INTO loans
                    (borrower,lender,principal,annual_rate,tenure_months,start_date,created_at)
                    VALUES(?,?,?,?,?,?,?)""",
                    (borrower,lender,float(principal),float(rate),months,start.isoformat(),datetime.now().isoformat(timespec="seconds")))
                loan_id = cur.lastrowid
                for no, amount, principal_part, interest_part, balance in schedule:
                    # Monthly due dates; day is clamped to the last day of each month.
                    month_index = start.month - 1 + no
                    year = start.year + month_index // 12
                    month = month_index % 12 + 1
                    import calendar
                    day = min(start.day, calendar.monthrange(year, month)[1])
                    due = date(year, month, day).isoformat()
                    conn.execute("""INSERT INTO installments
                        (loan_id,installment_no,due_date,amount,principal_part,interest_part,balance)
                        VALUES(?,?,?,?,?,?,?)""",
                        (loan_id,no,due,float(amount),float(principal_part),float(interest_part),float(balance)))
            flash("Loan added and repayment schedule generated.", "success")
            return redirect(url_for("loan_detail", loan_id=loan_id))
        except (KeyError, ValueError, InvalidOperation) as exc:
            flash(str(exc) or "Please check the entered values.", "error")
    return render_template("new_loan.html", today=date.today().isoformat())

@app.route("/loan/<int:loan_id>")
def loan_detail(loan_id):
    with db() as conn:
        loan = conn.execute("SELECT * FROM loans WHERE id=?", (loan_id,)).fetchone()
        if not loan:
            flash("Loan not found.", "error")
            return redirect(url_for("index"))
        refresh_overdue(conn, loan_id)
        installments = conn.execute("""
            SELECT i.*, COALESCE((SELECT SUM(p.amount) FROM payments p
                WHERE p.installment_id=i.id),0) AS recorded_payments
            FROM installments i WHERE i.loan_id=? ORDER BY installment_no
        """, (loan_id,)).fetchall()
        total_paid = conn.execute("""SELECT COALESCE(SUM(p.amount),0) FROM payments p
            JOIN installments i ON i.id=p.installment_id WHERE i.loan_id=?""", (loan_id,)).fetchone()[0]
        total_due = sum((Decimal(str(i["amount"])) for i in installments), Decimal("0"))
        total_remaining = sum((max(Decimal("0"), Decimal(str(i["amount"]))-Decimal(str(i["paid_amount"]))) for i in installments), Decimal("0"))
        payments = conn.execute("""SELECT p.*, i.installment_no FROM payments p
            JOIN installments i ON i.id=p.installment_id WHERE i.loan_id=?
            ORDER BY p.payment_date DESC, p.id DESC""", (loan_id,)).fetchall()
    return render_template("loan_detail.html", loan=loan, installments=installments,
        payments=payments, total_paid=money(total_paid), total_due=money(total_due),
        total_remaining=money(total_remaining))

@app.route("/payment/<int:installment_id>", methods=["POST"])
def record_payment(installment_id):
    try:
        amount = money(request.form["amount"])
        payment_date = date.fromisoformat(request.form["payment_date"])
        mode = request.form["mode"].strip()
        reference = request.form.get("reference", "").strip()
        if amount <= 0 or not mode:
            raise ValueError("Payment amount must be positive and payment mode is required.")
        with db() as conn:
            item = conn.execute("SELECT * FROM installments WHERE id=?", (installment_id,)).fetchone()
            if not item:
                raise ValueError("Installment not found.")
            outstanding = money(Decimal(str(item["amount"])) - Decimal(str(item["paid_amount"])))
            if amount > outstanding:
                raise ValueError(f"Payment exceeds this installment's outstanding amount (₹{outstanding}).")
            conn.execute("""INSERT INTO payments(installment_id,payment_date,amount,mode,reference)
                VALUES(?,?,?,?,?)""", (installment_id,payment_date.isoformat(),float(amount),mode,reference))
            new_paid = money(Decimal(str(item["paid_amount"])) + amount)
            status = "Paid" if new_paid >= money(item["amount"]) else "Partially Paid"
            conn.execute("UPDATE installments SET paid_amount=?, status=? WHERE id=?",
                         (float(new_paid),status,installment_id))
            loan_id = item["loan_id"]
        flash("Payment recorded successfully.", "success")
        return redirect(url_for("loan_detail", loan_id=loan_id))
    except (KeyError, ValueError, InvalidOperation) as exc:
        flash(str(exc) or "Invalid payment details.", "error")
        with db() as conn:
            item = conn.execute("SELECT loan_id FROM installments WHERE id=?", (installment_id,)).fetchone()
        return redirect(url_for("loan_detail", loan_id=item["loan_id"] if item else 1))

@app.route("/loan/<int:loan_id>/delete", methods=["POST"])
def delete_loan(loan_id):
    with db() as conn:
        conn.execute("DELETE FROM loans WHERE id=?", (loan_id,))
    flash("Loan and its local tracking records were deleted.", "success")
    return redirect(url_for("index"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
