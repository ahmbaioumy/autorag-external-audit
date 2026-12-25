"""Small invented SQLite databases for dummy runs. Not used for a real test."""
import datetime as dt
import random
import sqlite3

# theme -> (group table, its label, place table, its label, fact table, amount, count, extra table, its amount)
THEMES = {
    "a": ("loaf_kind", "kind_label", "oven_branch", "town_label", "crumb_sale", "sale_amount", "loaves",
          "crew_wage", "wage_amount"),
    "b": ("kite_model", "model_label", "dock_site", "shore_label", "kite_hire", "hire_fee", "hours",
          "dock_wage", "wage_amount"),
}


def make(path, theme, seed):
    group, glabel, place, plabel, fact, amount, count, extra, eamount = THEMES[theme]
    rnd = random.Random(seed)
    first = dt.date(2025, 1, 1)
    conn = sqlite3.connect(path)
    conn.executescript(f"""
        CREATE TABLE {group} ({group}_id INTEGER PRIMARY KEY, {glabel} TEXT);
        CREATE TABLE {place} ({place}_id INTEGER PRIMARY KEY, {plabel} TEXT);
        CREATE TABLE {fact} ({fact}_id INTEGER PRIMARY KEY, {fact}_date DATE,
            {group}_id INTEGER REFERENCES {group}({group}_id), {place}_id INTEGER REFERENCES {place}({place}_id),
            {count} INTEGER, {amount} INTEGER);
        CREATE TABLE {extra} ({extra}_id INTEGER PRIMARY KEY, {extra}_date DATE,
            {place}_id INTEGER REFERENCES {place}({place}_id), {eamount} INTEGER);
    """)
    conn.executemany(f"INSERT INTO {group} VALUES (?,?)", [(i, "Kind " + "ABCDE"[i - 1]) for i in range(1, 6)])
    conn.executemany(f"INSERT INTO {place} VALUES (?,?)",
                     [(i, ("North", "South", "East", "West")[i - 1]) for i in range(1, 5)])
    conn.executemany(f"INSERT INTO {fact} VALUES (?,?,?,?,?,?)",
                     [(n, (first + dt.timedelta(days=(n * 7) % 420)).isoformat(), rnd.randint(1, 5), rnd.randint(1, 4),
                       rnd.randint(1, 30), rnd.randint(10, 500)) for n in range(1, 2001)])
    conn.executemany(f"INSERT INTO {extra} VALUES (?,?,?,?)",
                     [(m * 4 + p, "%d-%02d-01" % (2025 + m // 12, m % 12 + 1), p, rnd.randint(2000, 9000))
                      for m in range(14) for p in range(1, 5)])
    conn.commit()
    conn.close()
