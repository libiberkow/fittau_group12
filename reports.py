"""
ממשק דוחות ניהוליים (למנהלים בלבד).

- דוח מנהל (סיכום): מנויים פעילים/לא פעילים, ממתינים לאישור, הרשמות, ביטולים,
  תפוסה, הכנסות ממנויים והכנסות מאימונים מיוחדים, והכנסות לפי חודש.
- דוחות 1-5: השאילתות מחלק א'. במקום CURDATE() מעבירים את התאריך של היום
  מפייתון (שעון ישראל), כדי שהדוח לא יהיה תלוי באזור הזמן של שרת המסד.
  "אימון שהתקיים" = Session_Date < היום.
"""
from flask import Blueprint, abort, render_template

import db
from auth import manager_required
from utils import MONTH_NAMES, VALID_SUBSCRIPTION_SQL, now, today

bp = Blueprint("reports", __name__, url_prefix="/reports")


# ---------------------------------------------------------------------------
# דוחות מחלק א'
# ---------------------------------------------------------------------------
# לכל דוח: כותרת, הסבר קצר, השאילתה, והעמודות להצגה (שם העמודה בתוצאה, כותרת, סוג).
# הסוג קובע את העיצוב: text / number / money / time / date

PART_A_REPORTS = {
    "slots": {
        "title": "תפוסה לפי מועד קבוע",
        "description": "לכל מועד קבוע: כמה אימונים התקיימו בו וכמה משתתפים יש בממוצע לאימון "
                       "(לפי הרשמות פעילות, כולל אימונים שלא נרשם אליהם איש). "
                       "ממוין מהמועד המבוקש ביותר.",
        "sql": """
            SELECT
              CASE SL.Week_Day
                WHEN 1 THEN 'ראשון' WHEN 2 THEN 'שני' WHEN 3 THEN 'שלישי' WHEN 4 THEN 'רביעי'
                WHEN 5 THEN 'חמישי' WHEN 6 THEN 'שישי' ELSE 'שבת'
              END AS week_day,
              SL.Start_Time,
              SL.Slot_Type,
              COUNT(DISTINCT S.Session_Date) AS num_of_sessions,
              ROUND(COUNT(R.Trainee_ID) / COUNT(DISTINCT S.Session_Date), 2) AS avg_trainees
            FROM Sessions AS S
            JOIN Slots AS SL
              ON S.Slot_ID = SL.Slot_ID
            LEFT JOIN Registrations AS R
              ON S.Slot_ID = R.Slot_ID
              AND S.Session_Date = R.Session_Date
              AND R.Cancel_Time IS NULL
            WHERE S.Session_Date < %(today)s
            GROUP BY SL.Slot_ID, SL.Week_Day, SL.Start_Time, SL.Slot_Type
            ORDER BY avg_trainees DESC, num_of_sessions DESC
        """,
        "columns": [("week_day", "יום", "text"), ("Start_Time", "שעה", "time"),
                    ("Slot_Type", "סוג", "text"), ("num_of_sessions", "אימונים שהתקיימו", "number"),
                    ("avg_trainees", "משתתפים בממוצע", "number")],
        "bar": "avg_trainees",
    },
    "ages": {
        "title": "העדפות מתאמנים לפי קבוצת גיל",
        "description": "על בסיס ההרשמות הפעילות לאימונים שהתקיימו: כמה מתאמנים שונים נרשמו בכל "
                       "קבוצת גיל, כמה הרשמות, כמה לאימונים מיוחדים, פילוח לבוקר/צהריים/ערב "
                       "וסך התשלומים הנוספים.",
        "sql": """
            SELECT
              Trainee_Ages.age_group,
              COUNT(DISTINCT Active_Regs.Trainee_ID) AS num_trainees,
              COUNT(Active_Regs.Trainee_ID) AS num_registrations,
              COUNT(CASE WHEN Active_Regs.Slot_Type = 'מיוחד' THEN 1 END) AS num_special,
              COUNT(CASE WHEN Active_Regs.Start_Time < '12:00:00' THEN 1 END) AS num_morning,
              COUNT(CASE WHEN Active_Regs.Start_Time >= '12:00:00'
                          AND Active_Regs.Start_Time < '17:00:00' THEN 1 END) AS num_noon,
              COUNT(CASE WHEN Active_Regs.Start_Time >= '17:00:00' THEN 1 END) AS num_evening,
              SUM(CASE WHEN Active_Regs.Amount_Paid IS NULL THEN 0
                       ELSE Active_Regs.Amount_Paid END) AS total_extra_paid
            FROM (SELECT T.Trainee_ID, T.Bdate,
                    CASE
                      WHEN TIMESTAMPDIFF(YEAR, T.Bdate, %(today)s) <= 25 THEN 'עד 25'
                      WHEN TIMESTAMPDIFF(YEAR, T.Bdate, %(today)s) <= 35 THEN '26-35'
                      WHEN TIMESTAMPDIFF(YEAR, T.Bdate, %(today)s) <= 45 THEN '36-45'
                      WHEN TIMESTAMPDIFF(YEAR, T.Bdate, %(today)s) <= 55 THEN '46-55'
                      ELSE '56 ומעלה'
                    END AS age_group
                  FROM Trainees AS T) AS Trainee_Ages
            LEFT JOIN
                 (SELECT R.Trainee_ID, R.Amount_Paid, SL.Slot_Type, SL.Start_Time
                  FROM Registrations AS R
                  JOIN Slots AS SL
                    ON R.Slot_ID = SL.Slot_ID
                  WHERE R.Cancel_Time IS NULL
                    AND R.Session_Date < %(today)s) AS Active_Regs
              ON Trainee_Ages.Trainee_ID = Active_Regs.Trainee_ID
            GROUP BY Trainee_Ages.age_group
            ORDER BY MAX(Trainee_Ages.Bdate) DESC
        """,
        "columns": [("age_group", "קבוצת גיל", "text"), ("num_trainees", "מתאמנים", "number"),
                    ("num_registrations", "הרשמות", "number"), ("num_special", "מתוכן מיוחדים", "number"),
                    ("num_morning", "בוקר", "number"), ("num_noon", "צהריים", "number"),
                    ("num_evening", "ערב", "number"), ("total_extra_paid", "תשלומים נוספים", "money")],
        "bar": "num_registrations",
    },
    "trainers": {
        "title": "פעילות מאמנים",
        "description": "לכל מאמן שהעביר לפחות אימון אחד: כמה אימונים רגילים ומיוחדים העביר בפועל, "
                       "וכמה הרשמות פעילות היו להם. ממוין לפי סך האימונים.",
        "sql": """
            SELECT
              T.Trainer_ID, T.F_Name AS trainer_first_name, T.L_Name AS trainer_last_name,
              COUNT(DISTINCT CASE WHEN S.Special_Name IS NOT NULL
                    THEN CONCAT(S.Session_Date, '-', S.Slot_ID) END) AS num_of_special_sessions,
              COUNT(DISTINCT CASE WHEN S.Special_Name IS NULL
                    THEN CONCAT(S.Session_Date, '-', S.Slot_ID) END) AS num_of_regular_sessions,
              COUNT(CASE WHEN S.Special_Name IS NOT NULL
                    THEN R.Trainee_ID END) AS registrations_to_special_sessions,
              COUNT(CASE WHEN S.Special_Name IS NULL
                    THEN R.Trainee_ID END) AS registrations_to_regular_sessions
            FROM Trainers AS T
            JOIN Sessions AS S
              ON T.Trainer_ID = S.Trainer_ID
            LEFT JOIN Registrations AS R
              ON S.Session_Date = R.Session_Date
              AND S.Slot_ID = R.Slot_ID
              AND R.Cancel_Time IS NULL
            WHERE S.Session_Date < %(today)s
            GROUP BY T.Trainer_ID, T.F_Name, T.L_Name
            ORDER BY num_of_special_sessions + num_of_regular_sessions DESC
        """,
        "columns": [("trainer_first_name", "שם פרטי", "text"), ("trainer_last_name", "שם משפחה", "text"),
                    ("num_of_regular_sessions", "אימונים רגילים", "number"),
                    ("num_of_special_sessions", "אימונים מיוחדים", "number"),
                    ("registrations_to_regular_sessions", "הרשמות לרגילים", "number"),
                    ("registrations_to_special_sessions", "הרשמות למיוחדים", "number")],
        "bar": None,
    },
    "specials": {
        "title": "ניצול הזכאות לאימונים מיוחדים",
        "description": "לכל מתאמן ולכל חודש שבו נרשם לאימון מיוחד: הרשמות פעילות, כמה מהן ללא "
                       "תשלום, כמה הרשמות בתשלום (כולל מבוטלות) וסך התשלום הנוסף.",
        "sql": """
            SELECT
              T.Trainee_ID, T.F_Name, T.L_Name,
              YEAR(R.Session_Date) AS session_year,
              MONTH(R.Session_Date) AS session_month,
              COUNT(CASE WHEN R.Cancel_Time IS NULL THEN 1 END) AS num_active_special,
              COUNT(CASE WHEN R.Cancel_Time IS NULL AND R.Is_Paid = 0 THEN 1 END) AS num_free_special,
              COUNT(CASE WHEN R.Is_Paid = 1 THEN 1 END) AS num_paid_special,
              SUM(R.Amount_Paid) AS total_extra_paid
            FROM Trainees AS T
            JOIN Registrations AS R
              ON T.Trainee_ID = R.Trainee_ID
            JOIN Slots AS S
              ON S.Slot_ID = R.Slot_ID
            WHERE S.Slot_Type = 'מיוחד'
            GROUP BY T.Trainee_ID, T.F_Name, T.L_Name, YEAR(R.Session_Date), MONTH(R.Session_Date)
            ORDER BY session_year, session_month, total_extra_paid DESC, T.F_Name
        """,
        "columns": [("F_Name", "שם פרטי", "text"), ("L_Name", "שם משפחה", "text"),
                    ("session_month", "חודש", "month"), ("session_year", "שנה", "year"),
                    ("num_active_special", "הרשמות פעילות", "number"),
                    ("num_free_special", "מתוכן חינם", "number"),
                    ("num_paid_special", "בתשלום", "number"),
                    ("total_extra_paid", "סך תשלום נוסף", "money")],
        "bar": None,
    },
    "daily": {
        "title": "סיכום יומי",
        "description": "לכל יום שבו התקיימו אימונים: מספר האימונים, ההרשמות הפעילות, ההרשמות "
                       "שבוטלו, וסך התשלומים הנוספים (כולל הרשמות שבוטלו).",
        "sql": """
            SELECT
              S.Session_Date,
              COUNT(DISTINCT S.Slot_ID) AS num_sessions,
              COUNT(CASE WHEN R.Cancel_Time IS NULL THEN R.Trainee_ID END) AS num_active_registrations,
              COUNT(CASE WHEN R.Cancel_Time IS NOT NULL THEN 1 END) AS num_canceled_registrations,
              SUM(CASE WHEN R.Amount_Paid IS NULL THEN 0 ELSE R.Amount_Paid END) AS total_extra_payments
            FROM Sessions AS S
            LEFT JOIN Registrations AS R
              ON S.Slot_ID = R.Slot_ID
              AND S.Session_Date = R.Session_Date
            WHERE S.Session_Date < %(today)s
            GROUP BY S.Session_Date
            ORDER BY S.Session_Date DESC
        """,
        "columns": [("Session_Date", "תאריך", "date"), ("num_sessions", "אימונים", "number"),
                    ("num_active_registrations", "הרשמות פעילות", "number"),
                    ("num_canceled_registrations", "ביטולים", "number"),
                    ("total_extra_payments", "תשלומים נוספים", "money")],
        "bar": "num_active_registrations",
    },
}


# ---------------------------------------------------------------------------
# דוח מנהל - סיכום
# ---------------------------------------------------------------------------

@bp.route("/")
@manager_required
def index():
    day = today()
    kpis = {
        "active": db.query_value(
            "SELECT COUNT(*) FROM Trainees AS T WHERE T.Approved = 1 AND " + VALID_SUBSCRIPTION_SQL,
            (day, day)),
        "inactive": db.query_value(
            "SELECT COUNT(*) FROM Trainees AS T WHERE T.Approved = 1 AND NOT " + VALID_SUBSCRIPTION_SQL,
            (day, day)),
        "pending": db.query_value("SELECT COUNT(*) FROM Trainees WHERE Approved = 0"),
    }

    # הרשמות וביטולים: לאימונים שהתקיימו, ולאימונים עתידיים
    regs = db.query_one(
        """
        SELECT
          COUNT(CASE WHEN R.Cancel_Time IS NULL AND TIMESTAMP(R.Session_Date, SL.Start_Time) <= %s THEN 1 END) AS past_active,
          COUNT(CASE WHEN R.Cancel_Time IS NULL AND TIMESTAMP(R.Session_Date, SL.Start_Time) > %s THEN 1 END) AS future_active,
          COUNT(CASE WHEN R.Cancel_Time IS NOT NULL THEN 1 END) AS cancelled,
          COUNT(*) AS total
        FROM Registrations AS R JOIN Slots AS SL ON R.Slot_ID = SL.Slot_ID
        """, (now(), now()))

    # תפוסה ממוצעת של אימונים שהתקיימו (הרשמות פעילות / מקסימום משתתפים)
    occupancy = db.query(
        """
        SELECT CASE WHEN S.Special_Name IS NULL THEN 'רגיל' ELSE 'מיוחד' END AS Kind,
               COUNT(*) AS Sessions,
               ROUND(100 * AVG(
                 (SELECT COUNT(*) FROM Registrations AS R
                  WHERE R.Session_Date = S.Session_Date AND R.Slot_ID = S.Slot_ID AND R.Cancel_Time IS NULL)
                 / CASE WHEN S.Special_Name IS NULL THEN 20 ELSE ST.Max_Participants END), 1) AS Occupancy
        FROM Sessions AS S LEFT JOIN Special_Types AS ST ON S.Special_Name = ST.Special_Name
        WHERE S.Session_Date < %s
        GROUP BY Kind
        ORDER BY Kind DESC
        """, (day,))

    income = db.query_one(
        """
        SELECT (SELECT COALESCE(SUM(Amount_Paid), 0) FROM Purchases) AS subscriptions,
               (SELECT COALESCE(SUM(Amount_Paid), 0) FROM Registrations) AS specials
        """)

    # הכנסות לפי חודש: מנויים לפי חודש הרכישה, אימונים מיוחדים לפי חודש ההרשמה (התשלום)
    monthly = db.query(
        """
        SELECT Y, M, SUM(Subs) AS Subscriptions, SUM(Extra) AS Specials, SUM(Subs) + SUM(Extra) AS Total
        FROM (
            SELECT YEAR(Purchase_Time) AS Y, MONTH(Purchase_Time) AS M, Amount_Paid AS Subs, 0 AS Extra
            FROM Purchases
            UNION ALL
            SELECT YEAR(Registration_Time), MONTH(Registration_Time), 0, Amount_Paid
            FROM Registrations WHERE Is_Paid = 1
        ) AS Payments
        GROUP BY Y, M
        ORDER BY Y DESC, M DESC
        """)
    # אורך הפס בכל שורה: אחוז מהחודש עם ההכנסה הגבוהה ביותר
    max_total = max((float(m["Total"]) for m in monthly), default=0)
    for m in monthly:
        m["Bar"] = round(100 * float(m["Total"]) / max_total) if max_total else 0

    return render_template("reports/index.html", kpis=kpis, regs=regs, occupancy=occupancy,
                           income=income, monthly=monthly,
                           month_names=MONTH_NAMES, reports=PART_A_REPORTS)


@bp.route("/<key>")
@manager_required
def report(key):
    rep = PART_A_REPORTS.get(key)
    if rep is None:
        abort(404)
    params = {"today": today()} if "%(today)s" in rep["sql"] else ()
    rows = db.query(rep["sql"], params)
    if rep["bar"]:  # אורך הפס בכל שורה: אחוז מהערך הגבוה ביותר בעמודה
        max_bar = max((float(r[rep["bar"]] or 0) for r in rows), default=0)
        for r in rows:
            r["_bar"] = round(100 * float(r[rep["bar"]] or 0) / max_bar) if max_bar else 0
    return render_template("reports/report.html", key=key, rep=rep, rows=rows,
                           month_names=MONTH_NAMES, reports=PART_A_REPORTS)
