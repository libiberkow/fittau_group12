"""
ממשק מתאמן: סטטוס מנוי, הצהרת בריאות, רכישת מנוי, לוח אימונים,
הרשמה לאימון, האימונים שלי וביטול הרשמה.

כללים שנאכפים כאן (כולם נבדקים בצד השרת, גם אם הכפתור מוסתר בתצוגה):
- פעולות של אימונים (לוח, הרשמה, הרשמות שלי, ביטול) רק למתאמן עם מנוי בתוקף.
- הרשמה: אימון עתידי בחלון של 14 יום, מנוי בתוקף גם היום וגם בתאריך האימון,
  יש מקום פנוי, לא נרשם/ביטל בעבר לאותו אימון, עד 3 אימונים רגילים בשבוע.
- אימון מיוחד: חינם אם יש פחות מ-2 הרשמות פעילות חינם באותו חודש, אחרת בתשלום
  (עם אישור תשלום). ההחלטה נשמרת ב-Is_Paid ו-Amount_Paid ולא מחושבת מחדש.
- ביטול: רק לאימון שעוד לא התחיל. ממלאים Cancel_Time (לא מוחקים). תשלום לא מוחזר.
"""
from collections import defaultdict
from datetime import timedelta
from functools import wraps

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

import db
import utils
from auth import trainee_required
from utils import (FREE_SPECIALS_PER_MONTH, REGISTRATION_WINDOW_DAYS, SESSIONS_SQL,
                   WEEKLY_REGULAR_LIMIT, add_session_fields, now, parse_date, today, week_start)

bp = Blueprint("trainee", __name__, url_prefix="/trainee")


def current_trainee():
    """פרטי המתאמן המחובר."""
    return db.query_one("SELECT * FROM Trainees WHERE Trainee_ID = %s", (session["user_id"],))


def active_subscription_required(view):
    """
    decorator לדפים של אימונים: רק מתאמן עם מנוי בתוקף.
    (לפי תשובת הפורום: בלי מנוי בתוקף אין גם צפייה בהרשמות ואין ביטול.)
    """
    @wraps(view)
    @trainee_required
    def wrapped(*args, **kwargs):
        trainee = current_trainee()
        if not utils.subscription_status(trainee)["valid"]:
            flash("הפעולה הזו זמינה רק למנויים בתוקף.", "error")
            return redirect(url_for("trainee.home"))
        return view(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------------------
# דף הבית: סטטוס מנוי
# ---------------------------------------------------------------------------

@bp.route("/")
@trainee_required
def home():
    trainee = current_trainee()
    status = utils.subscription_status(trainee)

    upcoming = []
    if status["valid"]:
        upcoming = [add_session_fields(s) for s in db.query(
            SESSIONS_SQL + """
            JOIN Registrations AS MY ON MY.Session_Date = S.Session_Date AND MY.Slot_ID = S.Slot_ID
            WHERE MY.Trainee_ID = %s AND MY.Cancel_Time IS NULL
              AND TIMESTAMP(S.Session_Date, SL.Start_Time) > %s
            ORDER BY S.Session_Date, SL.Start_Time
            LIMIT 3
            """, (trainee["Trainee_ID"], now()))]

    return render_template("trainee/home.html", trainee=trainee, status=status, upcoming=upcoming)


@bp.route("/health", methods=["POST"])
@trainee_required
def sign_health_declaration():
    if not request.form.get("confirm"):
        flash("כדי לאשר צריך לסמן שקראת את ההצהרה.", "error")
        return redirect(url_for("trainee.home"))
    db.execute("UPDATE Trainees SET Health_Declaration = 1 WHERE Trainee_ID = %s",
               (session["user_id"],))
    flash("הצהרת הבריאות נשמרה.", "success")
    return redirect(url_for("trainee.home"))


# ---------------------------------------------------------------------------
# רכישת מנוי
# ---------------------------------------------------------------------------

@bp.route("/purchase", methods=["GET", "POST"])
@trainee_required
def purchase():
    trainee = current_trainee()  # מתאמן מחובר תמיד מאושר (לא מאושר לא יכול להתחבר)
    periods = utils.get_periods(trainee["Trainee_ID"])
    start = utils.next_start_date(periods, today())
    plans = db.query("SELECT Plan_Name, Duration_Months, Price FROM Plans ORDER BY Duration_Months")

    # לכל מסלול: מתי יתחיל ועד מתי יהיה בתוקף אם ירכשו אותו עכשיו
    for plan in plans:
        plan["Start_Date"] = start
        plan["Last_Day"] = utils.add_months(start, plan["Duration_Months"]) - timedelta(days=1)

    if request.method == "POST":
        plan = next((p for p in plans if p["Plan_Name"] == request.form.get("plan_name")), None)
        if plan is None:
            flash("יש לבחור מסלול.", "error")
        else:
            # הסכום נשמר לפי המחיר הנוכחי. Purchase_ID נוצר אוטומטית (AUTO_INCREMENT).
            db.insert(
                """
                INSERT INTO Purchases (Purchase_Time, Amount_Paid, Start_Date, Trainee_ID, Plan_Name)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (now(), plan["Price"], start, trainee["Trainee_ID"], plan["Plan_Name"]),
            )
            flash(f"רכשת מנוי {plan['Plan_Name']}. המנוי בתוקף מ-{utils.fmt_date(start)} "
                  f"עד {utils.fmt_date(plan['Last_Day'])}.", "success")
            return redirect(url_for("trainee.home"))

    return render_template("trainee/purchase.html", plans=plans, start=start,
                           has_current=start != today())


# ---------------------------------------------------------------------------
# לוח אימונים
# ---------------------------------------------------------------------------

@bp.route("/schedule")
@active_subscription_required
def schedule():
    trainee = current_trainee()
    periods = utils.get_periods(trainee["Trainee_ID"])
    moment = now()

    sessions = [add_session_fields(s) for s in db.query(
        SESSIONS_SQL + """
        WHERE TIMESTAMP(S.Session_Date, SL.Start_Time) > %s
          AND TIMESTAMP(S.Session_Date, SL.Start_Time) <= %s
        ORDER BY S.Session_Date, SL.Start_Time
        """, (moment, moment + timedelta(days=REGISTRATION_WINDOW_DAYS)))]

    # ההרשמות שלי (כולל מבוטלות) לאימונים שבלוח
    my_regs = {(r["Session_Date"], r["Slot_ID"]): r for r in db.query(
        "SELECT Session_Date, Slot_ID, Cancel_Time, Is_Paid FROM Registrations "
        "WHERE Trainee_ID = %s AND Session_Date >= %s",
        (trainee["Trainee_ID"], moment.date()))}

    weekly = regular_counts_by_week(trainee["Trainee_ID"])
    monthly_free = free_special_counts_by_month(trainee["Trainee_ID"])

    # לכל אימון: מה המצב של המתאמן מולו (כדי להציג את הכפתור/ההודעה המתאימים)
    days = defaultdict(list)
    for s in sessions:
        reg = my_regs.get((s["Session_Date"], s["Slot_ID"]))
        if reg and reg["Cancel_Time"] is None:
            s["My_State"] = "registered"
        elif reg:
            s["My_State"] = "cancelled"
        elif not utils.is_valid_on(trainee, periods, s["Session_Date"]):
            s["My_State"] = "not_covered"
        elif s["Free_Spots"] == 0:
            s["My_State"] = "full"
        elif s["Special_Name"] is None and weekly[week_start(s["Session_Date"])] >= WEEKLY_REGULAR_LIMIT:
            s["My_State"] = "quota"
        else:
            s["My_State"] = "open"
        if s["Special_Name"]:
            month = (s["Session_Date"].year, s["Session_Date"].month)
            s["Will_Be_Free"] = monthly_free[month] < FREE_SPECIALS_PER_MONTH
        days[s["Session_Date"]].append(s)

    return render_template("trainee/schedule.html", days=sorted(days.items()),
                           weekly=weekly, limit=WEEKLY_REGULAR_LIMIT)


def regular_counts_by_week(trainee_id):
    """כמה הרשמות פעילות לאימונים רגילים יש למתאמן בכל שבוע (מפתח: יום ראשון של השבוע)."""
    counts = defaultdict(int)
    rows = db.query(
        """
        SELECT R.Session_Date FROM Registrations AS R
        JOIN Sessions AS S ON R.Session_Date = S.Session_Date AND R.Slot_ID = S.Slot_ID
        WHERE R.Trainee_ID = %s AND R.Cancel_Time IS NULL AND S.Special_Name IS NULL
          AND R.Session_Date >= %s
        """, (trainee_id, week_start(today())))
    for row in rows:
        counts[week_start(row["Session_Date"])] += 1
    return counts


def free_special_counts_by_month(trainee_id):
    """כמה הרשמות פעילות ללא תשלום לאימונים מיוחדים יש למתאמן בכל חודש (לפי חודש האימון)."""
    counts = defaultdict(int)
    rows = db.query(
        """
        SELECT YEAR(R.Session_Date) AS Y, MONTH(R.Session_Date) AS M, COUNT(*) AS N
        FROM Registrations AS R
        JOIN Sessions AS S ON R.Session_Date = S.Session_Date AND R.Slot_ID = S.Slot_ID
        WHERE R.Trainee_ID = %s AND R.Cancel_Time IS NULL AND R.Is_Paid = 0
          AND S.Special_Name IS NOT NULL
        GROUP BY YEAR(R.Session_Date), MONTH(R.Session_Date)
        """, (trainee_id,))
    for row in rows:
        counts[(row["Y"], row["M"])] = row["N"]
    return counts


# ---------------------------------------------------------------------------
# הרשמה לאימון
# ---------------------------------------------------------------------------

@bp.route("/register", methods=["POST"])
@active_subscription_required
def register_session():
    trainee = current_trainee()
    session_date = parse_date(request.form.get("session_date"))
    slot_id = request.form.get("slot_id", type=int)

    error, sess, is_paid = check_registration(trainee, session_date, slot_id)
    if error:
        flash(error, "error")
        return redirect(url_for("trainee.schedule"))

    # הרשמה בתשלום: קודם מציגים את המחיר ומבקשים אישור
    if is_paid and not request.form.get("confirm_payment"):
        return render_template("trainee/confirm_payment.html", s=sess)

    amount = sess["Special_Price"] if is_paid else 0
    db.insert(
        """
        INSERT INTO Registrations (Session_Date, Slot_ID, Trainee_ID, Registration_Time,
                                   Is_Paid, Amount_Paid, Cancel_Time)
        VALUES (%s, %s, %s, %s, %s, %s, NULL)
        """,
        (session_date, slot_id, trainee["Trainee_ID"], now(), 1 if is_paid else 0, amount),
    )
    name = f"ל-{sess['Special_Name']}" if sess["Special_Name"] else "ל-WOD (אימון רגיל)"
    paid_note = f" שילמת {utils.fmt_money(amount)}." if is_paid else ""
    flash(f"נרשמת {name} ביום {utils.fmt_weekday(session_date)} "
          f"{utils.fmt_date(session_date)} בשעה {utils.fmt_time(sess['Start_Time'])}.{paid_note}",
          "success")
    return redirect(url_for("trainee.schedule"))


def check_registration(trainee, session_date, slot_id):
    """
    בודק את כל כללי ההרשמה.
    מחזיר (שגיאה או None, פרטי האימון, האם ההרשמה בתשלום).
    """
    if session_date is None or slot_id is None:
        return "האימון לא נמצא.", None, False

    sess = db.query_one(SESSIONS_SQL + " WHERE S.Session_Date = %s AND S.Slot_ID = %s",
                        (session_date, slot_id))
    if sess is None:
        return "האימון לא נמצא.", None, False
    sess = add_session_fields(sess)
    moment = now()

    # 1. אימון עתידי, בתוך חלון ההרשמה
    if sess["Start"] <= moment:
        return "האימון כבר התחיל, אי אפשר להירשם אליו.", sess, False
    if sess["Start"] > moment + timedelta(days=REGISTRATION_WINDOW_DAYS):
        return "ההרשמה לאימון הזה עוד לא נפתחה (רק 14 יום מראש).", sess, False

    # 2. מנוי בתוקף גם בתאריך האימון (בתוקף היום כבר נבדק ב-decorator)
    periods = utils.get_periods(trainee["Trainee_ID"])
    if not utils.is_valid_on(trainee, periods, session_date):
        return "המנוי שלך לא בתוקף בתאריך האימון.", sess, False

    # 3. לא נרשם בעבר לאותו אימון (גם לא הרשמה שבוטלה)
    previous = db.query_one(
        "SELECT Cancel_Time FROM Registrations WHERE Session_Date = %s AND Slot_ID = %s AND Trainee_ID = %s",
        (session_date, slot_id, trainee["Trainee_ID"]))
    if previous and previous["Cancel_Time"] is None:
        return "כבר נרשמת לאימון הזה.", sess, False
    if previous:
        return "ביטלת בעבר את ההרשמה לאימון הזה, ולכן אי אפשר להירשם אליו שוב.", sess, False

    # 4. מקום פנוי
    if sess["Free_Spots"] <= 0:
        return "האימון מלא.", sess, False

    # 5. אימון רגיל: עד 3 הרשמות פעילות בשבוע (לפי תאריך האימון)
    if sess["Special_Name"] is None:
        start = week_start(session_date)
        count = db.query_value(
            """
            SELECT COUNT(*) FROM Registrations AS R
            JOIN Sessions AS S ON R.Session_Date = S.Session_Date AND R.Slot_ID = S.Slot_ID
            WHERE R.Trainee_ID = %s AND R.Cancel_Time IS NULL AND S.Special_Name IS NULL
              AND R.Session_Date BETWEEN %s AND %s
            """, (trainee["Trainee_ID"], start, start + timedelta(days=6)))
        if count >= WEEKLY_REGULAR_LIMIT:
            return (f"כבר יש לך {WEEKLY_REGULAR_LIMIT} הרשמות לאימונים רגילים בשבוע "
                    f"שמתחיל ב-{utils.fmt_date(start)} (ראשון עד שבת)."), sess, False
        return None, sess, False

    # 6. אימון מיוחד: חינם או בתשלום (לפי ההרשמות הפעילות ללא תשלום בחודש של האימון)
    free_count = db.query_value(
        """
        SELECT COUNT(*) FROM Registrations AS R
        JOIN Sessions AS S ON R.Session_Date = S.Session_Date AND R.Slot_ID = S.Slot_ID
        WHERE R.Trainee_ID = %s AND R.Cancel_Time IS NULL AND R.Is_Paid = 0
          AND S.Special_Name IS NOT NULL
          AND YEAR(R.Session_Date) = %s AND MONTH(R.Session_Date) = %s
        """, (trainee["Trainee_ID"], session_date.year, session_date.month))
    return None, sess, free_count >= FREE_SPECIALS_PER_MONTH


# ---------------------------------------------------------------------------
# האימונים שלי וביטול הרשמה
# ---------------------------------------------------------------------------

@bp.route("/my-sessions")
@active_subscription_required
def my_sessions():
    rows = [add_session_fields(s) for s in db.query(
        SESSIONS_SQL.replace("SELECT S.Session_Date,",
                             "SELECT MY.Registration_Time, MY.Cancel_Time, MY.Is_Paid, "
                             "MY.Amount_Paid AS Paid, S.Session_Date,", 1) + """
        JOIN Registrations AS MY ON MY.Session_Date = S.Session_Date AND MY.Slot_ID = S.Slot_ID
        WHERE MY.Trainee_ID = %s
        ORDER BY S.Session_Date DESC, SL.Start_Time DESC
        """, (session["user_id"],))]
    upcoming = [r for r in rows if r["Is_Future"] and r["Cancel_Time"] is None]
    upcoming.reverse()  # הקרוב ביותר ראשון
    history = [r for r in rows if not (r["Is_Future"] and r["Cancel_Time"] is None)]
    return render_template("trainee/my_sessions.html", upcoming=upcoming, history=history)


@bp.route("/cancel", methods=["POST"])
@active_subscription_required
def cancel_registration():
    session_date = parse_date(request.form.get("session_date"))
    slot_id = request.form.get("slot_id", type=int)
    reg = db.query_one(
        """
        SELECT R.Cancel_Time, R.Is_Paid, SL.Start_Time
        FROM Registrations AS R JOIN Slots AS SL ON R.Slot_ID = SL.Slot_ID
        WHERE R.Session_Date = %s AND R.Slot_ID = %s AND R.Trainee_ID = %s
        """, (session_date, slot_id, session["user_id"]))

    if reg is None or reg["Cancel_Time"] is not None:
        flash("לא נמצאה הרשמה פעילה לאימון הזה.", "error")
    elif utils.session_start(session_date, reg["Start_Time"]) <= now():
        flash("אפשר לבטל רק אימון שעוד לא התחיל.", "error")
    else:
        # ביטול = מילוי Cancel_Time. ההרשמה נשארת במסד לצורך הדוחות.
        db.execute(
            "UPDATE Registrations SET Cancel_Time = %s "
            "WHERE Session_Date = %s AND Slot_ID = %s AND Trainee_ID = %s",
            (now(), session_date, slot_id, session["user_id"]))
        note = " התשלום על האימון לא מוחזר." if reg["Is_Paid"] else ""
        flash(f"ההרשמה בוטלה.{note}", "success")
    # חוזרים לדף שממנו בוטלה ההרשמה (לוח האימונים או "האימונים שלי")
    if request.form.get("back") == "schedule":
        return redirect(url_for("trainee.schedule"))
    return redirect(url_for("trainee.my_sessions"))
