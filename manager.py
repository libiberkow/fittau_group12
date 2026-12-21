"""
ממשק מנהל: אישור משתמשים, פרטי מנויים, מאמנים והסמכות, סוגי אימונים מיוחדים,
מחירי מסלולים, לוח אימונים, קביעת אימונים (אחד או שבוע שלם) והחלפת מאמן.

כללים שנאכפים כאן:
- שיבוץ: רק מאמן פעיל (Removal_Date ריק). באימון מיוחד רק מאמן מוסמך לסוג.
  Special_Name מלא אם ורק אם המועד מסוג 'מיוחד'. נשמר המנהל ששיבץ (נדרס בהחלפה).
- אימונים חדשים רק לתאריך ושעה עתידיים, והמועד צריך להתאים ליום בשבוע.
- החלפת מאמן או סוג רק לאימון עתידי. שינוי סוג רק כשאין לאימון הרשמות פעילות.
- הסרת מאמן היא סופית (ממלאים Removal_Date). המנהל מאשר לפני ההסרה.
- אי אפשר להסיר הסמכה ממאמן שמשובץ לאימון עתידי מאותו סוג.
- טווחים (אין CHECK במסד): דרגת קושי 1-5, משתתפים 1-20, מחירים >= 0.
- הנחה שלנו: אי אפשר להוריד את מספר המשתתפים המרבי של סוג מתחת למספר
  ההרשמות הפעילות באימון עתידי מאותו סוג.
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

import db
import utils
from auth import manager_required
from utils import (SESSIONS_SQL, VALID_SUBSCRIPTION_SQL, add_session_fields, now, parse_date,
                   today, week_day_number, week_start)

bp = Blueprint("manager", __name__, url_prefix="/manager")


# ---------------------------------------------------------------------------
# פונקציות עזר
# ---------------------------------------------------------------------------

def parse_price(text):
    """ממיר טקסט למחיר. מחזיר None אם לא מספר או שלילי."""
    try:
        price = Decimal((text or "").strip())
    except InvalidOperation:
        return None
    return price if price >= 0 else None


def parse_int_in_range(text, low, high):
    """ממיר טקסט למספר שלם בטווח [low, high]. מחזיר None אם לא תקין."""
    try:
        value = int((text or "").strip())
    except ValueError:
        return None
    return value if low <= value <= high else None


def active_trainers():
    """מאמנים פעילים, כל אחד עם רשימת הסוגים שהוא מוסמך להם."""
    trainers = db.query(
        "SELECT Trainer_ID, F_Name, L_Name FROM Trainers WHERE Removal_Date IS NULL ORDER BY F_Name, L_Name")
    certs = db.query("SELECT Special_Name, Trainer_ID FROM Certifications")
    for t in trainers:
        t["Certs"] = [c["Special_Name"] for c in certs if c["Trainer_ID"] == t["Trainer_ID"]]
    return trainers


def validate_assignment(slot, session_date, trainer_id, special_name):
    """
    בודק שאפשר לשבץ את המאמן לאימון (במועד ובתאריך הנתונים).
    מחזיר הודעת שגיאה, או None אם הכל תקין.
    """
    trainer = db.query_one("SELECT Removal_Date FROM Trainers WHERE Trainer_ID = %s", (trainer_id,))
    if trainer is None:
        return "יש לבחור מאמן."
    if trainer["Removal_Date"] is not None:
        return "המאמן הוסר מהסטודיו ולא ניתן לשבץ אותו."

    if slot["Slot_Type"] == "רגיל":
        if special_name:
            return "למועד רגיל לא בוחרים סוג אימון מיוחד."
        return None

    # מועד מיוחד
    if not special_name:
        return "יש לבחור סוג אימון מיוחד."
    if db.query_one("SELECT 1 FROM Special_Types WHERE Special_Name = %s", (special_name,)) is None:
        return "סוג האימון לא קיים."
    certified = db.query_one(
        "SELECT 1 FROM Certifications WHERE Special_Name = %s AND Trainer_ID = %s",
        (special_name, trainer_id))
    if certified is None:
        return f"המאמן לא מוסמך ל-{special_name}."
    return None


def get_session(session_date, slot_id):
    sess = db.query_one(SESSIONS_SQL + " WHERE S.Session_Date = %s AND S.Slot_ID = %s",
                        (session_date, slot_id))
    if sess is None:
        abort(404)
    return add_session_fields(sess)


# ---------------------------------------------------------------------------
# דף הבית של המנהל
# ---------------------------------------------------------------------------

@bp.route("/")
@manager_required
def home():
    day = today()
    pending = db.query_value("SELECT COUNT(*) FROM Trainees WHERE Approved = 0")
    active = db.query_value(
        "SELECT COUNT(*) FROM Trainees AS T WHERE T.Approved = 1 AND " + VALID_SUBSCRIPTION_SQL,
        (day, day))
    today_sessions = [add_session_fields(s) for s in db.query(
        SESSIONS_SQL + " WHERE S.Session_Date = %s ORDER BY SL.Start_Time", (day,))]
    # מועדים עתידיים בשבועיים הקרובים שעוד לא נקבע בהם אימון
    unscheduled = count_unscheduled(day, day + timedelta(days=13))
    return render_template("manager/home.html", pending=pending, active=active,
                           today_sessions=today_sessions, unscheduled=unscheduled)


def count_unscheduled(first_day, last_day):
    """כמה מועדים קבועים בטווח התאריכים עוד לא נקבע בהם אימון (רק עתידיים)."""
    slots = db.query("SELECT Slot_ID, Week_Day, Start_Time FROM Slots")
    existing = {(s["Session_Date"], s["Slot_ID"]) for s in db.query(
        "SELECT Session_Date, Slot_ID FROM Sessions WHERE Session_Date BETWEEN %s AND %s",
        (first_day, last_day))}
    moment = now()
    count = 0
    day = first_day
    while day <= last_day:
        for slot in slots:
            if (slot["Week_Day"] == week_day_number(day)
                    and (day, slot["Slot_ID"]) not in existing
                    and utils.session_start(day, slot["Start_Time"]) > moment):
                count += 1
        day += timedelta(days=1)
    return count


# ---------------------------------------------------------------------------
# אישור משתמשים
# ---------------------------------------------------------------------------

@bp.route("/approvals")
@manager_required
def approvals():
    pending = db.query(
        "SELECT * FROM Trainees WHERE Approved = 0 ORDER BY Registration_Date, F_Name")
    return render_template("manager/approvals.html", pending=pending)


@bp.route("/approvals/<trainee_id>", methods=["POST"])
@manager_required
def approve(trainee_id):
    changed = db.execute("UPDATE Trainees SET Approved = 1 WHERE Trainee_ID = %s AND Approved = 0",
                         (trainee_id,))
    if changed:
        flash("המשתמש אושר ויכול עכשיו להתחבר ולרכוש מנוי.", "success")
    else:
        flash("המשתמש כבר אושר או לא נמצא.", "error")
    if request.form.get("back") == "detail":
        return redirect(url_for("manager.trainee_detail", trainee_id=trainee_id))
    return redirect(url_for("manager.approvals"))


# ---------------------------------------------------------------------------
# פרטי מנויים
# ---------------------------------------------------------------------------

@bp.route("/trainees")
@manager_required
def trainees():
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "")
    day = today()
    sql = f"""
        SELECT T.Trainee_ID, T.F_Name, T.L_Name, T.Email, T.Phone, T.Registration_Date,
               T.Approved, T.Health_Declaration,
               CASE WHEN T.Approved = 0 THEN 'pending'
                    WHEN {VALID_SUBSCRIPTION_SQL} THEN 'active'
                    ELSE 'inactive' END AS Status
        FROM Trainees AS T
    """
    params = [day, day]
    if search:
        sql += " WHERE CONCAT(T.F_Name, ' ', T.L_Name) LIKE %s OR T.Trainee_ID LIKE %s OR T.Email LIKE %s"
        like = f"%{search}%"
        params += [like, like, like]
    sql += " ORDER BY T.F_Name, T.L_Name"
    rows = db.query(sql, tuple(params))
    counts = {k: sum(1 for r in rows if r["Status"] == k) for k in ("active", "inactive", "pending")}
    if status_filter in counts:
        rows = [r for r in rows if r["Status"] == status_filter]
    return render_template("manager/trainees.html", trainees=rows, search=search,
                           status_filter=status_filter, counts=counts)


@bp.route("/trainees/<trainee_id>")
@manager_required
def trainee_detail(trainee_id):
    trainee = db.query_one("SELECT * FROM Trainees WHERE Trainee_ID = %s", (trainee_id,))
    if trainee is None:
        abort(404)
    status = utils.subscription_status(trainee)
    registrations = [add_session_fields(s) for s in db.query(
        SESSIONS_SQL.replace("SELECT S.Session_Date,",
                             "SELECT R.Registration_Time, R.Cancel_Time, R.Is_Paid, "
                             "R.Amount_Paid AS Paid, S.Session_Date,", 1) + """
        JOIN Registrations AS R ON R.Session_Date = S.Session_Date AND R.Slot_ID = S.Slot_ID
        WHERE R.Trainee_ID = %s
        ORDER BY S.Session_Date DESC, SL.Start_Time DESC
        """, (trainee_id,))]
    return render_template("manager/trainee_detail.html", trainee=trainee, status=status,
                           registrations=registrations)


# ---------------------------------------------------------------------------
# מאמנים והסמכות
# ---------------------------------------------------------------------------

@bp.route("/trainers", methods=["GET", "POST"])
@manager_required
def trainers():
    form = {"trainer_id": "", "first_name": "", "last_name": "", "phone": "", "birth_date": ""}
    if request.method == "POST":  # הוספת מאמן
        form = {k: request.form.get(k, "").strip() for k in form}
        error = None
        birth = parse_date(form["birth_date"])
        if any(not v for v in form.values()):
            error = "יש למלא את כל השדות."
        elif not (form["trainer_id"].isdigit() and len(form["trainer_id"]) == 9):
            error = "תעודת זהות צריכה להכיל 9 ספרות."
        elif birth is None or birth >= today():
            error = "תאריך הלידה לא תקין."
        elif db.query_one("SELECT 1 FROM Trainers WHERE Trainer_ID = %s", (form["trainer_id"],)):
            error = "כבר קיים מאמן עם תעודת הזהות הזו."
        if error:
            flash(error, "error")
        else:
            db.insert(
                "INSERT INTO Trainers (Trainer_ID, F_Name, L_Name, Phone, Bdate, Removal_Date) "
                "VALUES (%s, %s, %s, %s, %s, NULL)",
                (form["trainer_id"], form["first_name"], form["last_name"], form["phone"], birth))
            flash(f"המאמן {form['first_name']} {form['last_name']} נוסף. "
                  "אפשר עכשיו להוסיף לו הסמכות.", "success")
            return redirect(url_for("manager.trainers"))

    all_trainers = db.query(
        """
        SELECT T.*,
               (SELECT COUNT(*) FROM Sessions AS S JOIN Slots AS SL ON S.Slot_ID = SL.Slot_ID
                WHERE S.Trainer_ID = T.Trainer_ID
                  AND TIMESTAMP(S.Session_Date, SL.Start_Time) > %s) AS Future_Sessions
        FROM Trainers AS T
        ORDER BY T.Removal_Date IS NOT NULL, T.F_Name, T.L_Name
        """, (now(),))
    certs = db.query("SELECT Special_Name, Trainer_ID FROM Certifications ORDER BY Special_Name")
    types = db.query("SELECT Special_Name FROM Special_Types ORDER BY Special_Name")
    for t in all_trainers:
        t["Certs"] = [c["Special_Name"] for c in certs if c["Trainer_ID"] == t["Trainer_ID"]]
        t["Missing_Certs"] = [ty["Special_Name"] for ty in types if ty["Special_Name"] not in t["Certs"]]
    return render_template("manager/trainers.html", trainers=all_trainers, form=form)


@bp.route("/trainers/<trainer_id>/remove", methods=["GET", "POST"])
@manager_required
def remove_trainer(trainer_id):
    trainer = db.query_one("SELECT * FROM Trainers WHERE Trainer_ID = %s", (trainer_id,))
    if trainer is None:
        abort(404)
    if trainer["Removal_Date"] is not None:
        flash("המאמן כבר הוסר.", "error")
        return redirect(url_for("manager.trainers"))

    if request.method == "POST":
        # הסרה סופית: ממלאים Removal_Date. הנתונים והאימונים הקודמים נשמרים לדוחות.
        db.execute("UPDATE Trainers SET Removal_Date = %s WHERE Trainer_ID = %s", (today(), trainer_id))
        flash(f"המאמן {trainer['F_Name']} {trainer['L_Name']} הוסר מהסטודיו.", "success")
        return redirect(url_for("manager.trainers"))

    # דף אישור: מציג את האימונים העתידיים שהמאמן משובץ אליהם
    future = [add_session_fields(s) for s in db.query(
        SESSIONS_SQL + """
        WHERE S.Trainer_ID = %s AND TIMESTAMP(S.Session_Date, SL.Start_Time) > %s
        ORDER BY S.Session_Date, SL.Start_Time
        """, (trainer_id, now()))]
    return render_template("manager/remove_trainer.html", trainer=trainer, future=future)


@bp.route("/trainers/<trainer_id>/certifications", methods=["POST"])
@manager_required
def add_certification(trainer_id):
    special_name = request.form.get("special_name", "")
    trainer = db.query_one("SELECT Removal_Date FROM Trainers WHERE Trainer_ID = %s", (trainer_id,))
    if trainer is None or trainer["Removal_Date"] is not None:
        flash("אפשר לעדכן הסמכות רק למאמן פעיל.", "error")
    elif db.query_one("SELECT 1 FROM Special_Types WHERE Special_Name = %s", (special_name,)) is None:
        flash("יש לבחור סוג אימון.", "error")
    elif db.query_one("SELECT 1 FROM Certifications WHERE Special_Name = %s AND Trainer_ID = %s",
                      (special_name, trainer_id)):
        flash("המאמן כבר מוסמך לסוג הזה.", "error")
    else:
        db.insert("INSERT INTO Certifications (Special_Name, Trainer_ID) VALUES (%s, %s)",
                  (special_name, trainer_id))
        flash(f"ההסמכה ל-{special_name} נוספה.", "success")
    return redirect(url_for("manager.trainers"))


@bp.route("/trainers/<trainer_id>/certifications/remove", methods=["POST"])
@manager_required
def remove_certification(trainer_id):
    special_name = request.form.get("special_name", "")
    # לא ניתן להסיר הסמכה כל עוד המאמן משובץ לאימון עתידי מאותו סוג
    assigned = db.query(
        """
        SELECT S.Session_Date, SL.Start_Time FROM Sessions AS S
        JOIN Slots AS SL ON S.Slot_ID = SL.Slot_ID
        WHERE S.Trainer_ID = %s AND S.Special_Name = %s
          AND TIMESTAMP(S.Session_Date, SL.Start_Time) > %s
        ORDER BY S.Session_Date
        """, (trainer_id, special_name, now()))
    if assigned:
        dates = ", ".join(utils.fmt_date(a["Session_Date"]) for a in assigned[:3])
        flash(f"המאמן משובץ לאימוני {special_name} עתידיים ({dates}). "
              "קודם צריך להחליף את המאמן באימונים האלה.", "error")
    else:
        db.execute("DELETE FROM Certifications WHERE Special_Name = %s AND Trainer_ID = %s",
                   (special_name, trainer_id))
        flash(f"ההסמכה ל-{special_name} הוסרה.", "success")
    return redirect(url_for("manager.trainers"))


# ---------------------------------------------------------------------------
# סוגי אימונים מיוחדים
# ---------------------------------------------------------------------------

def read_special_type_form():
    """קורא ובודק את שדות סוג האימון. מחזיר (ערכים, שגיאה)."""
    difficulty = parse_int_in_range(request.form.get("difficulty"), 1, 5)
    max_participants = parse_int_in_range(request.form.get("max_participants"), 1, 20)
    price = parse_price(request.form.get("price"))
    if difficulty is None:
        return None, "דרגת הקושי צריכה להיות מספר שלם בין 1 ל-5."
    if max_participants is None:
        return None, "מספר המשתתפים המרבי צריך להיות מספר שלם בין 1 ל-20."
    if price is None:
        return None, "המחיר צריך להיות מספר גדול או שווה ל-0."
    return (difficulty, max_participants, price), None


@bp.route("/special-types", methods=["GET", "POST"])
@manager_required
def special_types():
    if request.method == "POST":  # יצירת סוג חדש
        name = request.form.get("special_name", "").strip()
        values, error = read_special_type_form()
        if not name:
            error = "יש לתת שם לסוג האימון."
        elif len(name) > 45:
            error = "השם ארוך מדי (עד 45 תווים)."
        elif db.query_one("SELECT 1 FROM Special_Types WHERE Special_Name = %s", (name,)):
            error = "כבר קיים סוג אימון בשם הזה."
        if error:
            flash(error, "error")
        else:
            db.insert("INSERT INTO Special_Types (Special_Name, Difficulty, Max_Participants, Price) "
                      "VALUES (%s, %s, %s, %s)", (name, *values))
            flash(f"סוג האימון {name} נוצר. כדי לקבוע אימונים מהסוג הזה צריך מאמן מוסמך.", "success")
            return redirect(url_for("manager.special_types"))

    types = db.query(
        """
        SELECT ST.*,
               (SELECT COUNT(*) FROM Certifications AS C JOIN Trainers AS T ON C.Trainer_ID = T.Trainer_ID
                WHERE C.Special_Name = ST.Special_Name AND T.Removal_Date IS NULL) AS Certified_Trainers
        FROM Special_Types AS ST
        ORDER BY ST.Special_Name
        """)
    return render_template("manager/special_types.html", types=types)


@bp.route("/special-types/<special_name>", methods=["POST"])
@manager_required
def update_special_type(special_name):
    values, error = read_special_type_form()
    if error is None:
        # הנחה שלנו: לא מורידים את המקסימום מתחת להרשמות הפעילות באימון עתידי מהסוג הזה
        busiest = db.query_value(
            """
            SELECT COALESCE(MAX(Active_Count), 0) FROM (
                SELECT COUNT(R.Trainee_ID) AS Active_Count
                FROM Sessions AS S
                JOIN Slots AS SL ON S.Slot_ID = SL.Slot_ID
                LEFT JOIN Registrations AS R ON R.Session_Date = S.Session_Date
                     AND R.Slot_ID = S.Slot_ID AND R.Cancel_Time IS NULL
                WHERE S.Special_Name = %s AND TIMESTAMP(S.Session_Date, SL.Start_Time) > %s
                GROUP BY S.Session_Date, S.Slot_ID) AS Future_Sessions
            """, (special_name, now()))
        if values[1] < busiest:
            error = (f"באחד האימונים העתידיים מסוג זה יש כבר {busiest} נרשמים, "
                     f"ולכן המקסימום לא יכול לרדת מתחת ל-{busiest}.")
    if error:
        flash(error, "error")
    else:
        db.execute("UPDATE Special_Types SET Difficulty = %s, Max_Participants = %s, Price = %s "
                   "WHERE Special_Name = %s", (*values, special_name))
        flash(f"הפרטים של {special_name} עודכנו.", "success")
    return redirect(url_for("manager.special_types"))


# ---------------------------------------------------------------------------
# מחירי מסלולים
# ---------------------------------------------------------------------------

@bp.route("/plans", methods=["GET", "POST"])
@manager_required
def plans():
    if request.method == "POST":
        plan_name = request.form.get("plan_name")
        price = parse_price(request.form.get("price"))
        if price is None:
            flash("המחיר צריך להיות מספר גדול או שווה ל-0.", "error")
        elif db.query_one("SELECT 1 FROM Plans WHERE Plan_Name = %s", (plan_name,)) is None:
            flash("המסלול לא נמצא.", "error")
        else:
            db.execute("UPDATE Plans SET Price = %s WHERE Plan_Name = %s", (price, plan_name))
            flash(f"המחיר של מנוי {plan_name} עודכן ל-{utils.fmt_money(price)}. "
                  "רכישות קודמות נשארות במחיר ששולם.", "success")
        return redirect(url_for("manager.plans"))

    all_plans = db.query(
        """
        SELECT PL.*, COUNT(P.Purchase_ID) AS Purchases, COALESCE(SUM(P.Amount_Paid), 0) AS Income
        FROM Plans AS PL LEFT JOIN Purchases AS P ON P.Plan_Name = PL.Plan_Name
        GROUP BY PL.Plan_Name, PL.Duration_Months, PL.Price
        ORDER BY PL.Duration_Months
        """)
    return render_template("manager/plans.html", plans=all_plans)


# ---------------------------------------------------------------------------
# לוח אימונים (תצוגה שבועית)
# ---------------------------------------------------------------------------

@bp.route("/schedule")
@manager_required
def schedule():
    start = week_start(parse_date(request.args.get("week")) or today())
    end = start + timedelta(days=6)
    slots = db.query("SELECT * FROM Slots ORDER BY Week_Day, Start_Time")
    sessions = {(s["Session_Date"], s["Slot_ID"]): add_session_fields(s) for s in db.query(
        SESSIONS_SQL + " WHERE S.Session_Date BETWEEN %s AND %s", (start, end))}

    # עמודה לכל יום, ובה כל המועדים הקבועים של אותו יום (עם האימון אם נקבע)
    moment = now()
    days = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        cells = []
        for slot in slots:
            if slot["Week_Day"] != week_day_number(day):
                continue
            cells.append({
                "slot": slot,
                "session": sessions.get((day, slot["Slot_ID"])),
                "can_schedule": utils.session_start(day, slot["Start_Time"]) > moment,
            })
        days.append({"date": day, "cells": cells, "is_today": day == moment.date()})

    open_slots = sum(1 for d in days for c in d["cells"] if c["session"] is None and c["can_schedule"])
    return render_template("manager/schedule.html", days=days, start=start, end=end,
                           prev_week=start - timedelta(days=7), next_week=start + timedelta(days=7),
                           open_slots=open_slots)


# ---------------------------------------------------------------------------
# קביעת אימון בודד
# ---------------------------------------------------------------------------

@bp.route("/sessions/new", methods=["GET", "POST"])
@manager_required
def new_session():
    session_date = parse_date(request.values.get("date"))
    slot_id = request.values.get("slot_id", type=int)
    slot = db.query_one("SELECT * FROM Slots WHERE Slot_ID = %s", (slot_id,)) if slot_id else None
    if session_date is None or slot is None:
        flash("יש לבחור מועד מהלוח.", "error")
        return redirect(url_for("manager.schedule"))
    back = url_for("manager.schedule", week=week_start(session_date).isoformat())

    # בדיקות על המועד עצמו
    if slot["Week_Day"] != week_day_number(session_date):
        flash("המועד לא מתאים ליום בשבוע של התאריך.", "error")
        return redirect(back)
    if utils.session_start(session_date, slot["Start_Time"]) <= now():
        flash("אפשר לקבוע אימונים רק למועד עתידי.", "error")
        return redirect(back)
    if db.query_one("SELECT 1 FROM Sessions WHERE Session_Date = %s AND Slot_ID = %s",
                    (session_date, slot_id)):
        flash("כבר נקבע אימון במועד הזה.", "error")
        return redirect(back)

    if request.method == "POST":
        trainer_id = request.form.get("trainer_id", "")
        special_name = request.form.get("special_name") or None
        error = validate_assignment(slot, session_date, trainer_id, special_name)
        if error:
            flash(error, "error")
        else:
            db.insert(
                "INSERT INTO Sessions (Session_Date, Slot_ID, Trainer_ID, Manager_ID, Special_Name) "
                "VALUES (%s, %s, %s, %s, %s)",
                (session_date, slot_id, trainer_id, session["user_id"], special_name))
            flash(f"האימון ביום {utils.fmt_weekday(session_date)} {utils.fmt_date(session_date)} "
                  f"בשעה {utils.fmt_time(slot['Start_Time'])} נקבע.", "success")
            return redirect(back)

    return render_template("manager/session_form.html", slot=slot, session_date=session_date,
                           trainers=active_trainers(), types=special_types_with_trainers(),
                           sess=None, back=back)


def special_types_with_trainers():
    """סוגי אימון שיש להם לפחות מאמן פעיל מוסמך אחד (רק אותם אפשר לקבוע)."""
    return db.query(
        """
        SELECT ST.Special_Name, ST.Difficulty, ST.Max_Participants FROM Special_Types AS ST
        WHERE EXISTS (SELECT 1 FROM Certifications AS C JOIN Trainers AS T ON C.Trainer_ID = T.Trainer_ID
                      WHERE C.Special_Name = ST.Special_Name AND T.Removal_Date IS NULL)
        ORDER BY ST.Special_Name
        """)


# ---------------------------------------------------------------------------
# עריכת אימון עתידי: החלפת מאמן / סוג
# ---------------------------------------------------------------------------

@bp.route("/sessions/<session_date>/<int:slot_id>", methods=["GET", "POST"])
@manager_required
def edit_session(session_date, slot_id):
    day = parse_date(session_date)
    if day is None:
        abort(404)
    sess = get_session(day, slot_id)
    back = url_for("manager.schedule", week=week_start(day).isoformat())
    registrations = db.query(
        """
        SELECT T.Trainee_ID, T.F_Name, T.L_Name, T.Phone, R.Registration_Time, R.Is_Paid, R.Amount_Paid
        FROM Registrations AS R JOIN Trainees AS T ON R.Trainee_ID = T.Trainee_ID
        WHERE R.Session_Date = %s AND R.Slot_ID = %s AND R.Cancel_Time IS NULL
        ORDER BY R.Registration_Time
        """, (day, slot_id))

    if request.method == "POST":
        if not sess["Is_Future"]:
            flash("אפשר לשנות רק אימון שעוד לא התחיל.", "error")
            return redirect(back)
        trainer_id = request.form.get("trainer_id", "")
        special_name = request.form.get("special_name") or None
        slot = {"Slot_Type": sess["Slot_Type"]}
        error = validate_assignment(slot, day, trainer_id, special_name)
        if error is None and special_name != sess["Special_Name"] and sess["Active_Count"] > 0:
            error = "אי אפשר לשנות את סוג האימון כשיש לו הרשמות פעילות."
        if error:
            flash(error, "error")
        else:
            # בהחלפה נשמר המנהל שביצע אותה (ולא המנהל שקבע את האימון במקור)
            db.execute(
                "UPDATE Sessions SET Trainer_ID = %s, Special_Name = %s, Manager_ID = %s "
                "WHERE Session_Date = %s AND Slot_ID = %s",
                (trainer_id, special_name, session["user_id"], day, slot_id))
            flash("האימון עודכן. ההרשמות של המתאמנים נשמרו.", "success")
            return redirect(back)

    return render_template("manager/session_form.html", slot=sess, session_date=day,
                           trainers=active_trainers(), types=special_types_with_trainers(),
                           sess=sess, registrations=registrations, back=back)


# ---------------------------------------------------------------------------
# קביעת שבוע שלם
# ---------------------------------------------------------------------------

@bp.route("/schedule/week", methods=["GET", "POST"])
@manager_required
def plan_week():
    start = week_start(parse_date(request.values.get("week")) or today())
    slots = db.query("SELECT * FROM Slots ORDER BY Week_Day, Start_Time")
    existing = {(s["Session_Date"], s["Slot_ID"]) for s in db.query(
        "SELECT Session_Date, Slot_ID FROM Sessions WHERE Session_Date BETWEEN %s AND %s",
        (start, start + timedelta(days=6)))}
    trainers = active_trainers()
    trainer_certs = {t["Trainer_ID"]: t["Certs"] for t in trainers}

    # ברירת מחדל לכל מועד: המאמן והסוג של האימון האחרון שנקבע באותו מועד לפני השבוע הזה
    # (אם המאמן עדיין פעיל ומוסמך). כך קביעת שבוע חדש היא בדרך כלל לחיצה אחת.
    previous = {s["Slot_ID"]: s for s in db.query(
        """
        SELECT S.Slot_ID, S.Trainer_ID, S.Special_Name FROM Sessions AS S
        WHERE S.Session_Date = (SELECT MAX(S2.Session_Date) FROM Sessions AS S2
                                WHERE S2.Slot_ID = S.Slot_ID AND S2.Session_Date < %s)
        """, (start,))}

    moment = now()
    rows = []
    for slot in slots:
        day = start + timedelta(days=slot["Week_Day"] - 1)
        row = {"slot": slot, "date": day, "state": "open", "trainer_id": "", "special_name": ""}
        if (day, slot["Slot_ID"]) in existing:
            row["state"] = "exists"
        elif utils.session_start(day, slot["Start_Time"]) <= moment:
            row["state"] = "past"
        else:
            prev = previous.get(slot["Slot_ID"])
            if prev and prev["Trainer_ID"] in trainer_certs:
                if prev["Special_Name"] is None or prev["Special_Name"] in trainer_certs[prev["Trainer_ID"]]:
                    row["trainer_id"] = prev["Trainer_ID"]
                    row["special_name"] = prev["Special_Name"] or ""
        rows.append(row)

    if request.method == "POST":
        created, errors = 0, []
        for row in rows:
            if row["state"] != "open":
                continue
            slot = row["slot"]
            trainer_id = request.form.get(f"trainer_{slot['Slot_ID']}", "")
            special_name = request.form.get(f"special_{slot['Slot_ID']}") or None
            row["trainer_id"], row["special_name"] = trainer_id, special_name or ""
            if not trainer_id:
                continue  # מועד שהמנהל השאיר ריק - לא קובעים בו אימון
            label = f"{utils.fmt_weekday(row['date'])} {utils.fmt_time(slot['Start_Time'])}"
            error = validate_assignment(slot, row["date"], trainer_id, special_name)
            if error:
                errors.append(f"{label}: {error}")
                continue
            db.insert(
                "INSERT INTO Sessions (Session_Date, Slot_ID, Trainer_ID, Manager_ID, Special_Name) "
                "VALUES (%s, %s, %s, %s, %s)",
                (row["date"], slot["Slot_ID"], trainer_id, session["user_id"], special_name))
            created += 1
        for error in errors:
            flash(error, "error")
        if created:
            flash(f"נקבעו {created} אימונים בשבוע {utils.fmt_date(start)}.", "success")
        if not errors:
            return redirect(url_for("manager.schedule", week=start.isoformat()))
        # אם היו שגיאות: מציגים שוב את הטופס, והאימונים שנקבעו מסומנים כקיימים
        return redirect(url_for("manager.plan_week", week=start.isoformat()))

    return render_template("manager/plan_week.html", rows=rows, start=start,
                           end=start + timedelta(days=6), trainers=trainers,
                           types=special_types_with_trainers(),
                           prev_week=start - timedelta(days=7), next_week=start + timedelta(days=7),
                           open_count=sum(1 for r in rows if r["state"] == "open"))
