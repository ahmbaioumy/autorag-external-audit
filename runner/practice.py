"""Small invented SQLite databases for dummy runs. Not used for a real test."""
import datetime as dt
import random
import sqlite3

# theme -> (group table, its label, place table, its label, fact table, amount, count, extra table, its amount,
#           log table whose group numbers do not all exist, helper table, the fact column that points to a helper)
THEMES = {
    "a": ("loaf_kind", "kind_label", "oven_branch", "town_label", "crumb_sale", "sale_amount", "loaves",
          "crew_wage", "wage_amount", "oven_log", "baker", "served_by"),
    "b": ("kite_model", "model_label", "dock_site", "shore_label", "kite_hire", "hire_fee", "hours",
          "dock_wage", "wage_amount", "dock_log", "skipper", "helped_by"),
}


def without_keys(source, target):
    """A copy with the same tables, columns, declared types and rows, but no primary key, foreign key, unique or
    index declaration. Returns what is left of those declarations, counted from the copy."""
    def quote(name):
        return '"%s"' % name.replace('"', '""')

    old, new = sqlite3.connect(source, timeout=60), sqlite3.connect(target)
    old.text_factory = new.text_factory = bytes  # rows are copied byte for byte, whatever their encoding
    try:
        listed = [(kind.decode(), name.decode(), sql.decode()) for kind, name, sql in old.execute(
            "SELECT type, name, sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'")]
        left = {"tables": 0, "primary_keys": 0, "foreign_keys": 0, "indexes": 0, "rows_equal": True}
        for kind, name, _sql in listed:
            if kind != "table":
                continue
            columns = [(c[1].decode(), c[2].decode()) for c in old.execute("PRAGMA table_info(%s)" % quote(name))]
            new.execute("CREATE TABLE %s (%s)" % (quote(name), ", ".join(
                ("%s %s" % (quote(column), declared)).strip() for column, declared in columns)))
            marks = ",".join("?" * len(columns))
            # text comes as bytes and is stored as text again
            values = ",".join("%s, typeof(%s)" % (quote(c), quote(c)) for c, _ in columns)
            rows = ([bytes(v).decode("utf-8", "replace") if k == b"text" else v
                     for v, k in zip(row[::2], row[1::2])]
                    for row in old.execute("SELECT %s FROM %s" % (values, quote(name))))
            new.executemany("INSERT INTO %s VALUES (%s)" % (quote(name), marks), rows)
            count = "SELECT count(*) FROM %s" % quote(name)
            left["tables"] += 1
            left["rows_equal"] &= old.execute(count).fetchone() == new.execute(count).fetchone()
            left["primary_keys"] += sum(c[5] > 0 for c in new.execute("PRAGMA table_info(%s)" % quote(name)))
            left["foreign_keys"] += len(new.execute("PRAGMA foreign_key_list(%s)" % quote(name)).fetchall())
            left["indexes"] += len(new.execute("PRAGMA index_list(%s)" % quote(name)).fetchall())
        for kind, _name, sql in listed:
            if kind == "view":
                new.execute(sql)
        new.commit()
    finally:
        old.close()
        new.close()
    return left


def make_wide(path, seed):
    """One wide table with short, unclear column names, mixed types and two declared keys."""
    rnd = random.Random(seed)
    first = dt.date(2025, 1, 1)
    kinds = [("cd", "TEXT"), ("fl", "INTEGER"), ("vl", "REAL"), ("nr", "INTEGER"), ("tx", "TEXT"), ("pc", "REAL"),
             ("st", "TEXT"), ("mx", "INTEGER")]
    value = {"cd": lambda i: "K%02d" % rnd.randint(1, 15), "fl": lambda i: rnd.randint(0, 1),
             "vl": lambda i: round(rnd.uniform(1, 900), 2), "nr": lambda i: rnd.randint(1000, 9999),
             "tx": lambda i: rnd.choice(("red", "green", "blue", "grey")),
             "pc": lambda i: round(rnd.uniform(0, 100), 1), "st": lambda i: rnd.choice(("open", "done", "held")),
             "mx": lambda i: rnd.randint(1, 100000)}
    columns = [("%s%02d" % (kind, i), declared, kind) for i in range(1, 9) for kind, declared in kinds]
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE grp_list (grp_id INTEGER PRIMARY KEY, lbl TEXT);
        CREATE TABLE br_list (br_id INTEGER PRIMARY KEY, nm TEXT);
        CREATE TABLE ledger_row (lr_id INTEGER PRIMARY KEY, grp_id INTEGER REFERENCES grp_list(grp_id),
            br_id INTEGER REFERENCES br_list(br_id), dt1 DATE, dt2 DATE, amt INTEGER, qty INTEGER, rtg INTEGER, %s);
    """ % ", ".join("%s %s" % (name, declared) for name, declared, _ in columns))
    conn.executemany("INSERT INTO grp_list VALUES (?,?)", list(enumerate(("Alpha", "Bravo", "Cedar", "Delta"), 1)))
    conn.executemany("INSERT INTO br_list VALUES (?,?)", list(enumerate(("Harbor", "Meadow", "Summit"), 1)))
    rows = []
    for n in range(1, 1501):
        day = first + dt.timedelta(days=(n * 7) % 420)
        rows.append([n, rnd.randint(1, 4), rnd.randint(1, 3), day.isoformat(),
                     (day + dt.timedelta(days=rnd.randint(1, 30))).isoformat(), rnd.randint(10, 900),
                     rnd.randint(1, 40), rnd.randint(1, 5)] + [value[kind](n) for _, _, kind in columns])
    conn.executemany("INSERT INTO ledger_row VALUES (%s)" % ",".join("?" * len(rows[0])), rows)
    conn.commit()
    conn.close()


def make_priced(path, seed):
    """Orders with a price and a count (a figure of two columns), several amounts, a text date as day/month/year and
    a table in which no column names one row."""
    rnd = random.Random(seed)
    first = dt.date(2025, 1, 1)
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE stall (stall_id INTEGER PRIMARY KEY, stall_label TEXT);
        CREATE TABLE stall_order (stall_order_id INTEGER PRIMARY KEY, order_date DATE,
            stall_id INTEGER REFERENCES stall(stall_id), unit_price REAL, qty INTEGER, total_amount REAL,
            tax_amount REAL, fee_amount REAL, extra_charge REAL, sent_on TEXT);
        CREATE TABLE stall_note (stall_id INTEGER, note_word TEXT);
    """)
    conn.executemany("INSERT INTO stall VALUES (?,?)", [(i, "Stall " + "ABCD"[i - 1]) for i in range(1, 5)])
    rows = []
    for n in range(1, 901):
        day = first + dt.timedelta(days=(n * 5) % 420)
        price, count = rnd.randint(2, 90) / 2, rnd.randint(1, 12)
        rows.append((n, day.isoformat(), rnd.randint(1, 4), price, count, round(price * count, 2),
                     rnd.randint(1, 900) / 10, rnd.randint(0, 200) / 10, rnd.randint(1, 500) / 10,
                     (day + dt.timedelta(days=rnd.randint(1, 20))).strftime("%d/%m/%Y")))
    conn.executemany("INSERT INTO stall_order VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    conn.executemany("INSERT INTO stall_note VALUES (?,?)",
                     [(rnd.randint(1, 4), rnd.choice(("open", "late", "busy"))) for _ in range(60)])
    conn.commit()
    conn.close()


def make(path, theme, seed):
    if theme == "m":
        return make_priced(path, seed)
    if theme == "w":
        return make_wide(path, seed)
    group, glabel, place, plabel, fact, amount, count, extra, eamount, log, helper, served = THEMES[theme]
    rnd = random.Random(seed)
    more = random.Random(seed + 1)  # the later columns do not change the numbers of the earlier ones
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
        CREATE TABLE {log} ({log}_id INTEGER PRIMARY KEY, {log}_date DATE, {group}_id INTEGER, minutes INTEGER);
        CREATE TABLE {helper} ({helper}_id INTEGER PRIMARY KEY, {helper}_label TEXT);
        ALTER TABLE {fact} ADD COLUMN paid_date DATE;
        ALTER TABLE {fact} ADD COLUMN rating INTEGER;
        ALTER TABLE {fact} ADD COLUMN batch_code TEXT;
        ALTER TABLE {fact} ADD COLUMN {served} INTEGER;
    """)
    conn.executemany(f"INSERT INTO {group} VALUES (?,?)", [(i, "Kind " + "ABCDE"[i - 1]) for i in range(1, 6)])
    conn.executemany(f"INSERT INTO {place} VALUES (?,?)",
                     [(i, ("North", "South", "East", "West")[i - 1]) for i in range(1, 5)])
    conn.executemany(f"INSERT INTO {fact} ({fact}_id, {fact}_date, {group}_id, {place}_id, {count}, {amount}) "
                     "VALUES (?,?,?,?,?,?)",
                     [(n, (first + dt.timedelta(days=(n * 7) % 420)).isoformat(), rnd.randint(1, 5), rnd.randint(1, 4),
                       rnd.randint(1, 30), rnd.randint(10, 500)) for n in range(1, 2001)])
    conn.executemany(f"INSERT INTO {extra} VALUES (?,?,?,?)",
                     [(m * 4 + p, "%d-%02d-01" % (2025 + m // 12, m % 12 + 1), p, rnd.randint(2000, 9000))
                      for m in range(14) for p in range(1, 5)])
    helpers = [101 + i for i in range(8)]
    conn.executemany(f"INSERT INTO {helper} VALUES (?,?)",
                     [(h, "Helper " + "ABCDEFGH"[i]) for i, h in enumerate(helpers)])
    # paid some days after the sale: the two dates give different monthly totals
    conn.executemany(f"UPDATE {fact} SET paid_date = date({fact}_date, ?), rating = ?, batch_code = ?, "
                     f"{served} = ? WHERE {fact}_id = ?",
                     [("+%d days" % more.randint(1, 45), more.randint(1, 5), "B%02d" % more.randint(1, 20),
                       more.choice(helpers), n) for n in range(1, 2001)])
    # group numbers 6 and 7 do not exist: a link by name that the values do not support
    conn.executemany(f"INSERT INTO {log} VALUES (?,?,?,?)",
                     [(n, (first + dt.timedelta(days=(n * 11) % 420)).isoformat(), more.randint(1, 7),
                       more.randint(5, 90)) for n in range(1, 241)])
    conn.commit()
    conn.close()
