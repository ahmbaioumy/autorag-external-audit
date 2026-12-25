"""The administrator's rule for table links, fixed before any run. It needs no knowledge of the true links.

Accept a proposed link if the app recommends it, or offers it without a warning, AND the data supports it: every
filled value of the child column exists in the parent column, and the parent column is filled and unique.
"""
import sqlite3


def quote(name):
    return '"%s"' % name.replace('"', '""')


def judge(database, link):
    """(accept, reason) from the runner's own copy of the database."""
    if link.get("warning") and not link.get("recommended"):
        return False, "offered with a warning and not recommended"
    child, column = quote(link["child"]), "c." + quote(link["child_column"])
    parent, key = quote(link["parent"]), "p." + quote(link["parent_column"])
    conn = sqlite3.connect(database, timeout=60)
    conn.text_factory = lambda b: b.decode("utf-8", "replace")
    try:
        # an unknown table or column is an error here, not an empty result
        for table, name in ((link["child"], link["child_column"]), (link["parent"], link["parent_column"])):
            columns = [c[1].lower() for c in conn.execute("PRAGMA table_info(%s)" % quote(table))]
            if name.lower() not in columns:
                return False, "table or column not found in the data"
        filled = "%s IS NOT NULL AND %s <> ''"
        rows, values, different = conn.execute("SELECT count(*), count(CASE WHEN %s THEN 1 END), count(DISTINCT %s) FROM %s p"
                                               % (filled % (key, key), key, parent)).fetchone()
        if not rows or values != rows:
            return False, "the parent column is not filled"
        if different != rows:
            return False, "the parent column is not unique"
        missing = conn.execute("SELECT count(*) FROM %s c WHERE %s AND NOT EXISTS (SELECT 1 FROM %s p WHERE %s = %s)"
                               % (child, filled % (column, column), parent, key, column)).fetchone()[0]
        if missing:
            return False, "%d filled child values are not in the parent column" % missing
    finally:
        conn.close()
    return True, "offered by the app and supported by the data"
