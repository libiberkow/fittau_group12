"""
הגדרות האפליקציה.

פרטי החיבור למסד נקראים ממשתני סביבה (os.environ).
- במחשב המקומי: אם לא הוגדרו משתני סביבה, משתמשים בערכי ברירת המחדל שלמטה
  (root / root, כמו בתרגול). כל אחת יכולה לשנות את הסיסמה המקומית שלה כאן.
- ב-Azure: מגדירים את המשתנים ב-App Service תחת Configuration > Application settings,
  כך שהסיסמה של המסד בענן לא נשמרת בקוד ולא עולה ל-GitHub.
"""
import os

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "root"),
    "database": os.environ.get("DB_NAME", "FITTAU"),
}

# הערה: Azure Database for MySQL דורש חיבור מוצפן (SSL).
# mysql-connector-python משתמש ב-SSL כברירת מחדל כשהשרת תומך בו, ולכן לא צריך הגדרה נוספת.

# מפתח סודי שבעזרתו Flask חותם על ה-session. ב-Azure מגדירים ערך אקראי משלכן.
SECRET_KEY = os.environ.get("SECRET_KEY", "fittau-local-dev-key")

# Azure מגדיר את המשתנה WEBSITE_HOSTNAME. כך יודעים אם האתר רץ בענן (HTTPS).
RUNNING_ON_AZURE = "WEBSITE_HOSTNAME" in os.environ
