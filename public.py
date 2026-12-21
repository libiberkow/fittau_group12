"""
דף הבית של הסטודיו למבקרים שלא מחוברים.

דף הבית מציג נתונים אמיתיים מהמסד: סוגי האימונים המיוחדים, מחירי המסלולים,
והלוח השבועי הקבוע (המועדים ושעות הפעילות).
"""
from flask import render_template

import db
from utils import SESSION_LENGTH, VALID_SUBSCRIPTION_SQL, WEEKDAY_NAMES, to_time, today

def landing_page():
    """דף הבית למבקרים שלא מחוברים (נקרא מ-app.home)."""
    types = db.query(
        """
        SELECT ST.*
        FROM Special_Types AS ST
        WHERE EXISTS (SELECT 1 FROM Certifications AS C JOIN Trainers AS T ON C.Trainer_ID = T.Trainer_ID
                      WHERE C.Special_Name = ST.Special_Name AND T.Removal_Date IS NULL)
        ORDER BY ST.Difficulty DESC, ST.Special_Name
        """)
    plans = db.query("SELECT * FROM Plans ORDER BY Duration_Months")
    slots = db.query("SELECT * FROM Slots ORDER BY Week_Day, Start_Time")

    # הלוח השבועי הקבוע ושעות הפעילות בכל יום
    week = []
    for day_number, day_name in WEEKDAY_NAMES.items():
        day_slots = [s for s in slots if s["Week_Day"] == day_number]
        hours = None
        if day_slots:
            first = to_time(day_slots[0]["Start_Time"])
            last_end = (day_slots[-1]["Start_Time"] + SESSION_LENGTH)
            hours = (first, last_end)
        week.append({"name": day_name, "slots": day_slots, "hours": hours})

    day = today()
    stats = {
        "weekly": len(slots),
        "special_weekly": sum(1 for s in slots if s["Slot_Type"] == "מיוחד"),
        "members": db.query_value(
            "SELECT COUNT(*) FROM Trainees AS T WHERE T.Approved = 1 AND " + VALID_SUBSCRIPTION_SQL,
            (day, day)),
        "types": len(types),
    }
    return render_template("public/home.html", types=types, plans=plans,
                           week=week, stats=stats)
