"""
FITTAU - אפליקציית Web לניהול סטודיו קרוספיט.

הקובץ הראשי: יוצר את אפליקציית Flask, טוען הגדרות, ורושם את קובצי ה-routes.
כל ממשק נמצא בקובץ נפרד (Blueprint), כדי שכל אחת מאיתנו תעבוד בקובץ משלה:
    auth.py     - התחברות, רישום והרשאות
    trainee.py  - ממשק מתאמן
    manager.py  - ממשק מנהל
    reports.py  - דוחות ניהוליים
    public.py   - דף הבית למבקרים

הרצה מקומית:  python app.py   ואז לפתוח http://127.0.0.1:5000
הרצה ב-Azure: gunicorn --bind=0.0.0.0 --timeout 600 app:app
"""
import os
import tempfile
from datetime import timedelta

import mysql.connector
from flask import Flask, redirect, render_template, session, url_for
from flask_session import Session

import auth
import config
import db
import manager
import public
import reports
import trainee
import utils

app = Flask(__name__)

# --- חיבור למסד (כמו בתרגול 6) ---
app.config["DB_CONFIG"] = config.DB_CONFIG
db.init_app(app)

# --- session (כמו בתרגול 7) ---
app.config.update(
    SECRET_KEY=config.SECRET_KEY,
    SESSION_TYPE="filesystem",
    SESSION_FILE_DIR=os.path.join(tempfile.gettempdir(), "fittau_sessions"),
    SESSION_PERMANENT=True,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    SESSION_REFRESH_EACH_REQUEST=True,
    SESSION_COOKIE_SECURE=config.RUNNING_ON_AZURE,  # רק ב-HTTPS. מקומית האתר רץ ב-HTTP
)
Session(app)

# --- פילטרים לתצוגה (תאריכים, שעות, כסף) ---
utils.register_filters(app)

# --- הממשקים ---
app.register_blueprint(auth.bp)
app.register_blueprint(trainee.bp)
app.register_blueprint(manager.bp)
app.register_blueprint(reports.bp)


@app.context_processor
def inject_user():
    """משתנים שזמינים בכל תבנית: מי מחובר."""
    return {
        "current_role": session.get("role"),
        "current_name": session.get("name"),
    }


@app.route("/")
def home():
    """דף הבית: משתמש מחובר עובר לממשק שלו, ומבקר רואה את דף הסטודיו."""
    role = session.get("role")
    if role == "manager":
        return redirect(url_for("manager.home"))
    if role == "trainee":
        return redirect(url_for("trainee.home"))
    return public.landing_page()


# --- טיפול בשגיאות (כמו בתרגול 6) ---
@app.errorhandler(mysql.connector.Error)
def handle_db_error(e):
    app.logger.error("Database error: %s", e)
    return render_template("error.html",
                           title="אין חיבור למסד הנתונים",
                           message="לא הצלחנו לגשת לנתונים כרגע. נסו שוב בעוד כמה דקות."), 500


@app.errorhandler(404)
def page_not_found(e):
    return render_template("error.html",
                           title="הדף לא נמצא",
                           message="ייתכן שהקישור שגוי או שהדף הוסר."), 404


if __name__ == "__main__":
    app.run(debug=True)
