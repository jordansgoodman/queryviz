import duckdb

DB_FILE = "data.duckdb"
con = duckdb.connect(DB_FILE)

# recreate table cleanly
con.execute("DROP TABLE IF EXISTS query_plans")

con.execute("""
CREATE TABLE query_plans (
    db_object VARCHAR,
    plan_text JSON
)
""")

views = con.execute("""
SELECT table_name
FROM information_schema.views
WHERE table_schema = 'main'
AND table_name NOT LIKE 'duckdb_%'
AND table_name NOT LIKE 'sqlite_%'
AND table_name NOT LIKE 'pragma_%'
""").fetchall()

print(f"Found {len(views)} user views")

for (view_name,) in views:
    print(f"Capturing JSON plan for {view_name}")

    # 👇 THIS is the fix
    row = con.execute(
        f"EXPLAIN (FORMAT JSON) SELECT * FROM {view_name}"
    ).fetchone()

    plan_json = row[1]  # not row[0]

    con.execute(
        "INSERT INTO query_plans VALUES (?, ?)",
        [view_name, plan_json]
    )

print("Done.")
con.close()
