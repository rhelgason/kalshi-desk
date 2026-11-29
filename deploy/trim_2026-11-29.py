"""One-off (11-29): the first run of the new retention (Training's rolling month, tiered snapshots, orders 30 days),
checking that every Training balance is unchanged, then VACUUM FULL to give the space back. Run on the server."""
import os, sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desk.paper.ledger import Ledger  # noqa: E402

url = os.environ["DATABASE_URL"]
conn = psycopg.connect(url, autocommit=True)
size = lambda: conn.execute("SELECT pg_size_pretty(pg_database_size(current_database()))").fetchone()[0]
print("before:", size())
schemas = ["public", "real"] + [r[0] for r in conn.execute(
    "SELECT schema_name FROM information_schema.schemata WHERE schema_name LIKE 'office\\_%' ORDER BY 1")]
for schema in schemas:
    led = Ledger(url, schema)
    led.refresh_season()
    if schema == "public":
        keys = [r["strategy"] for r in led._rows("SELECT strategy FROM accounts")]
        snap = lambda: {k: (round(a.cash, 4), sorted((t, round(p.yes, 4), round(p.no, 4)) for t, p in a.positions.items()))
                        for k, a in led.load_accounts(0.0, keys).items()}
        before = snap()
        led.prune_logs(force=True)
        after = snap()
        # a cent of tolerance (float sums in a different order); positions must match exactly
        bad = [k for k in before if k not in after or abs(before[k][0] - after[k][0]) > 0.01 or before[k][1] != after[k][1]]
        print("public balances unchanged:", not bad, bad[:5])
        if bad:
            sys.exit("STOP: Training balances moved")
    else:
        led.prune_logs(force=True)
    for t in ("equity", "fills", "settlements", "orders", "market_tape", "decisions", "runs", "transfers"):
        conn.execute(f"VACUUM FULL {schema}.{t}")
    print(schema, "done; database now", size())
print("after:", size())
