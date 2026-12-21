"""
סקריפט חד-פעמי: מגבב (hash) את הסיסמאות שבנתוני ההתחלה.

נתוני ההתחלה נטענו עם סיסמאות בטקסט רגיל (למשל Pass1001!). האפליקציה בודקת
סיסמאות מול גיבוב, ולכן צריך להריץ את הסקריפט פעם אחת על כל מסד:
    - על המסד המקומי של כל אחת (אחרי טעינת ה-DDL ונתוני ההתחלה)
    - על המסד ב-Azure (עם משתני הסביבה של Azure, ראו README)

הרצה:  python hash_passwords.py

הסקריפט בטוח להרצה חוזרת: סיסמה שכבר מגובבת לא תגובב שוב.
הסיסמאות להתחברות לא משתנות - ממשיכים להתחבר עם Admin123! וכו'.
"""
import mysql.connector
from werkzeug.security import generate_password_hash

import config

# גיבוב של werkzeug תמיד מתחיל בשם השיטה, למשל "scrypt:" או "pbkdf2:"
HASH_PREFIXES = ("scrypt:", "pbkdf2:")


def hash_table(cursor, table, id_column):
    cursor.execute(f"SELECT {id_column}, Password FROM {table}")
    rows = cursor.fetchall()
    changed = 0
    for user_id, password in rows:
        if password.startswith(HASH_PREFIXES):
            continue  # כבר מגובב
        cursor.execute(f"UPDATE {table} SET Password = %s WHERE {id_column} = %s",
                       (generate_password_hash(password), user_id))
        changed += 1
    print(f"{table}: גובבו {changed} סיסמאות מתוך {len(rows)}")


def main():
    connection = mysql.connector.connect(**config.DB_CONFIG, autocommit=True)
    cursor = connection.cursor()
    try:
        hash_table(cursor, "Managers", "Manager_ID")
        hash_table(cursor, "Trainees", "Trainee_ID")
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()
