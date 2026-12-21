"""
עבודה מול מסד הנתונים - באותו מבנה שלמדנו בתרגול 6:
1. חיבור אחד למסד לכל בקשה (get_db), שנסגר אוטומטית בסוף הבקשה (close_db).
2. cursor אחד לכל פעולה (get_cursor).
3. פונקציות עזר שה-routes משתמשים בהן: query, query_one, execute, insert.

חשוב: שמות הטבלאות בשאילתות נכתבים בדיוק כמו ב-DDL (Sessions ולא sessions),
כי בשרת לינוקס MySQL מבחין בין אותיות גדולות לקטנות.
"""
from contextlib import contextmanager

import mysql.connector
from flask import current_app, g


def get_db():
    """מחזיר את החיבור של הבקשה הנוכחית, ופותח אותו רק בפעם הראשונה."""
    if "db" not in g:
        g.db = mysql.connector.connect(
            **current_app.config["DB_CONFIG"],
            autocommit=True,
        )
    return g.db


def close_db(exc=None):
    """סוגר את החיבור בסוף כל בקשה."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app):
    """מבקש מ-Flask להפעיל את close_db בסוף כל בקשה."""
    app.teardown_appcontext(close_db)


@contextmanager
def get_cursor():
    """cursor שמחזיר כל שורה כמילון, ונסגר תמיד בסוף - גם אם הייתה שגיאה."""
    cursor = get_db().cursor(dictionary=True, buffered=True)
    try:
        yield cursor
    finally:
        cursor.close()


def query(sql, params=()):
    """שאילתת SELECT שמחזירה את כל השורות (רשימה של מילונים)."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def query_one(sql, params=()):
    """שאילתת SELECT שמחזירה שורה אחת (מילון) או None."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def query_value(sql, params=()):
    """שאילתה שמחזירה ערך בודד, למשל COUNT(*). מחזירה None אם אין שורות."""
    row = query_one(sql, params)
    if row is None:
        return None
    return list(row.values())[0]


def execute(sql, params=()):
    """UPDATE / DELETE. מחזיר כמה שורות השתנו."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def insert(sql, params=()):
    """INSERT. מחזיר את המפתח שנוצר (למשל Purchase_ID שהוא AUTO_INCREMENT)."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid
