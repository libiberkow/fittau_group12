"""
פונקציות עזר משותפות לכל חלקי האפליקציה:
- זמן: השעה הנוכחית בישראל, שבוע ראשון-שבת, המרת יום בשבוע.
- תצוגה: פילטרים של Jinja לתאריכים, שעות וכסף.
- מנוי: חישוב תוקף מנוי לפי הרכישות (תכונה נגזרת שלא נשמרת במסד).
- אימונים: שעת התחלה של אימון ותפוסה.
"""
import calendar
import os
import time
from datetime import date, datetime, timedelta

from flask import url_for

import db

# ---------------------------------------------------------------------------
# זמן
# ---------------------------------------------------------------------------

# השרת ב-Azure עובד לפי UTC (שעתיים פחות מישראל).
# מגדירים לתהליך את אזור הזמן של ישראל, ואז datetime.now() מחזיר שעון ישראל.
# בכל השאילתות מעבירים את הזמן מפייתון כפרמטר, ולא משתמשים ב-NOW() או CURDATE()
# של MySQL, כדי שהאתר לא יהיה תלוי באזור הזמן של שרת המסד.
os.environ["TZ"] = "Asia/Jerusalem"
if hasattr(time, "tzset"):  # tzset קיים בלינוקס (Azure ו-Mac). ב-Windows שעון המחשב כבר מקומי.
    time.tzset()

REGISTRATION_WINDOW_DAYS = 14   # חלון הרשמה: 14 הימים הקרובים
SESSION_LENGTH = timedelta(hours=1)  # משך כל אימון בסטודיו
REGULAR_CAPACITY = 20           # מקסימום משתתפים באימון רגיל
WEEKLY_REGULAR_LIMIT = 3        # הרשמות פעילות לאימונים רגילים בשבוע
FREE_SPECIALS_PER_MONTH = 2     # הרשמות חינם לאימונים מיוחדים בחודש

WEEKDAY_NAMES = {1: "ראשון", 2: "שני", 3: "שלישי", 4: "רביעי",
                 5: "חמישי", 6: "שישי", 7: "שבת"}
MONTH_NAMES = ["", "ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי",
               "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]


def now():
    """הרגע הנוכחי בשעון ישראל (בלי שניות, כדי שיהיה נקי לשמירה ולתצוגה)."""
    return datetime.now().replace(second=0, microsecond=0)


def today():
    return now().date()


def week_day_number(d):
    """מחזיר את היום בשבוע לפי ההגדרה במסד: 1=ראשון ... 7=שבת."""
    # בפייתון weekday() מחזיר 0=שני ... 6=ראשון
    return (d.weekday() + 1) % 7 + 1


def week_start(d):
    """יום ראשון של השבוע שבו נמצא התאריך d (שבוע = ראשון עד שבת)."""
    return d - timedelta(days=week_day_number(d) - 1)


def to_time(value):
    """MySQL מחזיר עמודת TIME כ-timedelta. הפונקציה ממירה ל-time רגיל."""
    if isinstance(value, timedelta):
        return (datetime.min + value).time()
    return value


def session_start(session_date, start_time):
    """רגע תחילת האימון (תאריך + שעת התחלה של המועד הקבוע)."""
    return datetime.combine(session_date, to_time(start_time))


def add_months(d, months):
    """
    מוסיף חודשים לתאריך, כמו DATE_ADD(..., INTERVAL n MONTH) ב-MySQL:
    אם היום לא קיים בחודש היעד (למשל 31 בפברואר), לוקחים את היום האחרון בחודש.
    """
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def parse_date(text):
    """ממיר טקסט בפורמט YYYY-MM-DD לתאריך. מחזיר None אם הטקסט לא תקין."""
    try:
        return date.fromisoformat((text or "").strip())
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# פילטרים לתצוגה ב-Jinja
# ---------------------------------------------------------------------------

def fmt_date(value):
    """25.12.2026"""
    if not value:
        return ""
    return value.strftime("%d.%m.%Y")


def fmt_datetime(value):
    """25.12.2026 18:30"""
    if not value:
        return ""
    return value.strftime("%d.%m.%Y %H:%M")


def fmt_time(value):
    """18:00 (מקבל time או timedelta)"""
    if value is None:
        return ""
    return to_time(value).strftime("%H:%M")


def fmt_money(value):
    """₪1,250 או ₪62.50"""
    if value is None:
        value = 0
    value = float(value)
    if value == int(value):
        return f"₪{int(value):,}"
    return f"₪{value:,.2f}"


def fmt_weekday(value):
    """שם היום בעברית. מקבל תאריך או מספר יום (1-7)."""
    if isinstance(value, (date, datetime)):
        value = week_day_number(value)
    return WEEKDAY_NAMES.get(value, "")


# איורים לסוגי האימונים: static/art/<שם-הסוג>.svg (למשל power-hour.svg).
# לסוג חדש שאין לו איור מוצג איור כללי (משקולת).
ART_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "art")


def art_url(special_name=None):
    """כתובת האיור של סוג אימון. בלי שם (אימון רגיל) - איור הקטלבל."""
    slug = (special_name or "regular").strip().lower().replace(" ", "-")
    if not os.path.exists(os.path.join(ART_DIR, f"{slug}.svg")):
        slug = "generic"
    return url_for("static", filename=f"art/{slug}.svg")


# ---------------------------------------------------------------------------
# תמונות
# ---------------------------------------------------------------------------
# תמונות שמורות בתיקייה static/photos (למשל hero.jpg - תמונת הפתיח בדף הבית).

def photo_url(key):
    """כתובת תמונה מהתיקייה static/photos לפי שם הקובץ בלי סיומת."""
    return url_for("static", filename=f"photos/{key}.jpg")


def fmt_month(value):
    """שם החודש בעברית (מקבל תאריך)"""
    return MONTH_NAMES[value.month] if value else ""


def register_filters(app):
    app.jinja_env.globals["art"] = art_url
    app.jinja_env.globals["photo"] = photo_url
    app.jinja_env.filters["month"] = fmt_month
    app.jinja_env.filters["date"] = fmt_date
    app.jinja_env.filters["datetime"] = fmt_datetime
    app.jinja_env.filters["hhmm"] = fmt_time
    app.jinja_env.filters["money"] = fmt_money
    app.jinja_env.filters["weekday"] = fmt_weekday


# ---------------------------------------------------------------------------
# מנוי
# ---------------------------------------------------------------------------
# תקופת רכישה: מ-Start_Date (כולל) עד Start_Date + משך המסלול (לא כולל).
# כלומר המנוי בתוקף עד היום שלפני (התחלה + משך).

def get_periods(trainee_id):
    """כל רכישות המנוי של המתאמן, כל אחת עם סוף התקופה (End_Exclusive = היום שאחרי היום האחרון בתוקף)."""
    periods = db.query(
        """
        SELECT P.Purchase_ID, P.Purchase_Time, P.Amount_Paid, P.Plan_Name, P.Start_Date,
               DATE_ADD(P.Start_Date, INTERVAL PL.Duration_Months MONTH) AS End_Exclusive
        FROM Purchases AS P
        JOIN Plans AS PL ON P.Plan_Name = PL.Plan_Name
        WHERE P.Trainee_ID = %s
        ORDER BY P.Start_Date
        """,
        (trainee_id,),
    )
    for p in periods:
        p["Last_Day"] = p["End_Exclusive"] - timedelta(days=1)  # היום האחרון בתוקף, לתצוגה
    return periods


def paid_on(periods, day):
    """האם יש תקופה ששולמה שמכסה את התאריך day."""
    return any(p["Start_Date"] <= day < p["End_Exclusive"] for p in periods)


def is_valid_on(trainee, periods, day):
    """מנוי בתוקף = הצהרת בריאות חתומה + תקופה ששולמה שמכסה את התאריך."""
    return trainee["Health_Declaration"] == 1 and paid_on(periods, day)


def paid_until(periods, day):
    """
    היום האחרון ברצף התקופות ששולמו, החל מהתקופה שמכסה את day.
    רכישה חדשה מתחילה ביום שבו הקודמת נגמרת, ולכן התקופות יוצרות רצף.
    מחזיר None אם day לא מכוסה.
    """
    end = None
    for p in periods:
        if p["Start_Date"] <= day < p["End_Exclusive"]:
            end = p["End_Exclusive"]
    if end is None:
        return None
    extended = True
    while extended:  # מאריכים את הרצף כל עוד יש תקופה שמתחילה בדיוק בסוף הנוכחית
        extended = False
        for p in periods:
            if p["Start_Date"] == end:
                end = p["End_Exclusive"]
                extended = True
    return end - timedelta(days=1)


def next_start_date(periods, day):
    """
    תאריך ההתחלה של מנוי חדש שנרכש ביום day:
    אם אין מנוי שתקופתו טרם הסתיימה - day עצמו.
    אחרת - היום שאחרי סיום התקופה האחרונה שנרכשה.
    """
    last_end = max((p["End_Exclusive"] for p in periods), default=None)
    if last_end is None or last_end <= day:
        return day
    return last_end


def subscription_status(trainee):
    """
    מחזיר מילון עם כל מה שצריך כדי להציג ולבדוק את מצב המנוי של מתאמן:
    valid (בתוקף היום), valid_until (היום האחרון בתוקף), reason (למה לא בתוקף), periods.
    """
    periods = get_periods(trainee["Trainee_ID"])
    day = today()
    paid_today = paid_on(periods, day)
    status = {
        "periods": periods,
        "health_ok": trainee["Health_Declaration"] == 1,
        "paid_today": paid_today,
        "valid": is_valid_on(trainee, periods, day),
        "valid_until": paid_until(periods, day) if paid_today else None,
        "reason": None,
    }
    reasons = []
    if not paid_today:
        future = [p for p in periods if p["Start_Date"] > day]
        if future:
            reasons.append(f"המנוי הבא מתחיל ב-{fmt_date(future[0]['Start_Date'])}.")
        elif periods:
            last_day = max(p["End_Exclusive"] for p in periods) - timedelta(days=1)
            reasons.append(f"תוקף המנוי הסתיים ב-{fmt_date(last_day)}.")
        else:
            reasons.append("עדיין לא נרכש מנוי.")
    if not status["health_ok"]:
        reasons.append("כדי שהמנוי יהיה בתוקף צריך לאשר הצהרת בריאות.")
    status["reason"] = " ".join(reasons) or None
    return status


# תנאי SQL לשימוש בשאילתות: "למתאמן T יש מנוי בתוקף בתאריך %s"
# (מקבל פרמטר אחד: התאריך)
VALID_SUBSCRIPTION_SQL = """
    (T.Health_Declaration = 1 AND EXISTS (
        SELECT 1 FROM Purchases AS P
        JOIN Plans AS PL ON P.Plan_Name = PL.Plan_Name
        WHERE P.Trainee_ID = T.Trainee_ID
          AND P.Start_Date <= %s
          AND DATE_ADD(P.Start_Date, INTERVAL PL.Duration_Months MONTH) > %s))
"""


# ---------------------------------------------------------------------------
# אימונים
# ---------------------------------------------------------------------------

# שאילתת בסיס לאימונים: פרטי המועד, המאמן, הסוג, התפוסה ומספר ההרשמות הפעילות.
# המשתמשות מוסיפות WHERE ו-ORDER BY לפי הצורך.
SESSIONS_SQL = """
    SELECT S.Session_Date, S.Slot_ID, S.Special_Name, S.Trainer_ID, S.Manager_ID,
           SL.Slot_Type, SL.Week_Day, SL.Start_Time,
           ADDTIME(SL.Start_Time, '01:00:00') AS End_Time,
           ST.Difficulty, ST.Price AS Special_Price,
           CASE WHEN S.Special_Name IS NULL THEN 20 ELSE ST.Max_Participants END AS Capacity,
           TR.F_Name AS Trainer_F_Name, TR.L_Name AS Trainer_L_Name,
           M.F_Name AS Manager_F_Name, M.L_Name AS Manager_L_Name,
           (SELECT COUNT(*) FROM Registrations AS R
            WHERE R.Session_Date = S.Session_Date AND R.Slot_ID = S.Slot_ID
              AND R.Cancel_Time IS NULL) AS Active_Count
    FROM Sessions AS S
    JOIN Slots AS SL ON S.Slot_ID = SL.Slot_ID
    JOIN Trainers AS TR ON S.Trainer_ID = TR.Trainer_ID
    JOIN Managers AS M ON S.Manager_ID = M.Manager_ID
    LEFT JOIN Special_Types AS ST ON S.Special_Name = ST.Special_Name
"""


def add_session_fields(session):
    """מוסיף לשורת אימון שדות מחושבים: רגע ההתחלה, מקומות פנויים, אחוז תפוסה."""
    session["Start"] = session_start(session["Session_Date"], session["Start_Time"])
    session["Free_Spots"] = max(session["Capacity"] - session["Active_Count"], 0)
    session["Fill_Percent"] = round(100 * session["Active_Count"] / session["Capacity"]) if session["Capacity"] else 0
    session["Is_Future"] = session["Start"] > now()
    return session
