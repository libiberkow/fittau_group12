"""
התחברות, רישום והתנתקות + בדיקת הרשאות.

אין במסד טבלת Users: מתאמנים ומנהלים שמורים בטבלאות נפרדות.
לכן ההתחברות מחפשת את הדוא"ל בשתי הטבלאות, והרישום בודק שהדוא"ל ות.ז
לא קיימים באף אחת מהן.

מה נשמר ב-session אחרי התחברות:
    session["user_id"] - ת.ז של המשתמש
    session["role"]    - "trainee" או "manager"
    session["name"]    - שם פרטי, לתצוגה בתפריט
"""
from functools import wraps

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import db
from utils import parse_date, today

bp = Blueprint("auth", __name__)

MIN_PASSWORD_LENGTH = 6


# ---------------------------------------------------------------------------
# סיסמאות
# ---------------------------------------------------------------------------
# הסיסמאות נשמרות במסד כגיבוב (hash) ולא כטקסט רגיל: מהגיבוב אי אפשר לשחזר את
# הסיסמה, אבל אפשר לבדוק אם סיסמה שהוקלדה מתאימה לו.
# את הסיסמאות שבנתוני ההתחלה מגבבים פעם אחת עם הסקריפט hash_passwords.py.

def hash_password(password):
    return generate_password_hash(password)


def password_matches(stored_hash, password):
    """True אם הסיסמה שהוקלדה מתאימה לגיבוב השמור."""
    try:
        return check_password_hash(stored_hash, password)
    except ValueError:
        # הערך השמור אינו גיבוב (כלומר hash_passwords.py לא הורץ על המסד הזה)
        return False


# ---------------------------------------------------------------------------
# בדיקת הרשאות (decorators)
# ---------------------------------------------------------------------------

def role_required(role):
    """
    decorator שמוודא שהמשתמש מחובר ושהתפקיד שלו מתאים.
    משתמש שלא מחובר מועבר לדף ההתחברות.
    """
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                if session.get("user_id"):
                    flash("אין לך הרשאה לדף הזה.", "error")
                    return redirect(url_for("home"))
                flash("צריך להתחבר כדי להמשיך.", "info")
                return redirect(url_for("auth.login"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


trainee_required = role_required("trainee")
manager_required = role_required("manager")


# ---------------------------------------------------------------------------
# התחברות והתנתקות
# ---------------------------------------------------------------------------

@bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("home"))

    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        # 1. מנהל?
        manager = db.query_one(
            "SELECT Manager_ID, F_Name, Password FROM Managers WHERE Email = %s", (email,))
        if manager and password_matches(manager["Password"], password):
            start_session(manager["Manager_ID"], "manager", manager["F_Name"])
            return redirect(url_for("manager.home"))

        # 2. מתאמן?
        trainee = db.query_one(
            "SELECT Trainee_ID, F_Name, Password, Approved FROM Trainees WHERE Email = %s", (email,))
        if trainee and password_matches(trainee["Password"], password):
            if trainee["Approved"] != 1:
                # הפרטים נכונים, אבל מנהל עוד לא אישר את הרישום
                return render_template("auth/pending.html", name=trainee["F_Name"])
            start_session(trainee["Trainee_ID"], "trainee", trainee["F_Name"])
            return redirect(url_for("trainee.home"))

        flash("הדוא\"ל או הסיסמה לא נכונים.", "error")

    return render_template("auth/login.html", email=email)


def start_session(user_id, role, name):
    session.clear()
    session["user_id"] = user_id
    session["role"] = role
    session["name"] = name


@bp.route("/logout")
def logout():
    session.clear()
    flash("התנתקת מהמערכת.", "info")
    return redirect(url_for("auth.login"))


# ---------------------------------------------------------------------------
# רישום מתאמן חדש
# ---------------------------------------------------------------------------

REGISTER_FIELDS = ["trainee_id", "first_name", "last_name", "email", "phone", "birth_date",
                   "city", "street", "house_number"]


@bp.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("home"))

    form = {field: "" for field in REGISTER_FIELDS}
    if request.method == "POST":
        form = {field: request.form.get(field, "").strip() for field in REGISTER_FIELDS}
        form["email"] = form["email"].lower()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        health = 1 if request.form.get("health_declaration") else 0

        errors = validate_registration(form, password, password2)
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            db.insert(
                """
                INSERT INTO Trainees (Trainee_ID, Email, F_Name, L_Name, Phone, Bdate, Password,
                                      City, Street, House_Number, Registration_Date,
                                      Health_Declaration, Approved)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0)
                """,
                (form["trainee_id"], form["email"], form["first_name"], form["last_name"],
                 form["phone"], form["birth_date"], hash_password(password), form["city"],
                 form["street"], form["house_number"], today(), health),
            )
            return render_template("auth/pending.html", name=form["first_name"], just_registered=True)

    return render_template("auth/register.html", form=form, today=today())


def validate_registration(form, password, password2):
    """בודק את טופס הרישום ומחזיר רשימת שגיאות (ריקה אם הכל תקין)."""
    errors = []
    if any(not form[field] for field in REGISTER_FIELDS):
        errors.append("יש למלא את כל השדות.")
    if not (form["trainee_id"].isdigit() and len(form["trainee_id"]) == 9):
        errors.append("תעודת זהות צריכה להכיל 9 ספרות.")
    if "@" not in form["email"]:
        errors.append("כתובת הדוא\"ל לא תקינה.")
    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"הסיסמה צריכה להכיל לפחות {MIN_PASSWORD_LENGTH} תווים.")
    if password != password2:
        errors.append("הסיסמאות לא זהות.")

    birth = parse_date(form["birth_date"])
    if birth is None:
        errors.append("תאריך הלידה לא תקין.")
    elif birth >= today():
        errors.append("תאריך הלידה צריך להיות בעבר.")

    # ייחודיות בין שתי הטבלאות (אין טבלת Users משותפת, ולכן הבדיקה באפליקציה)
    if not errors:
        taken_id = db.query_one(
            "SELECT 1 FROM Trainees WHERE Trainee_ID = %s "
            "UNION SELECT 1 FROM Managers WHERE Manager_ID = %s",
            (form["trainee_id"], form["trainee_id"]))
        if taken_id:
            errors.append("כבר קיים משתמש עם תעודת הזהות הזו.")
        taken_email = db.query_one(
            "SELECT 1 FROM Trainees WHERE Email = %s UNION SELECT 1 FROM Managers WHERE Email = %s",
            (form["email"], form["email"]))
        if taken_email:
            errors.append("כבר קיים משתמש עם כתובת הדוא\"ל הזו.")
    return errors
