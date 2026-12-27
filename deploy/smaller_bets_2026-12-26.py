"""One-off (12-26, research/slump_2026_12/README.md): real money goes to small, equal bets. Shows the changes; writes them
only with --apply. The friends' offices copy the owner's policy and staff within ~10 minutes (desk/offices.py sync_playbook).

    python deploy/smaller_bets_2026-12-26.py            # what would change
    python deploy/smaller_bets_2026-12-26.py --apply
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desk import hr  # noqa: E402
from desk.paper.ledger import Ledger  # noqa: E402

APPLY = "--apply" in sys.argv
POOL = {"bet_pct": 0.02, "window_cap": 0.08}  # were 4% (VPs 8%) and 16%
POLICY = {"promote_min_confidence": 0.99}  # good weeks don't predict the next one: nobody gets bigger bets for a streak
ASSOCIATE = ["maker_btc", "maker_eth", "maker_xrp", "maker_bnb", "maker_near", "maker_zec", "maker_sol", "maker_doge",
             "maker_wti", "maker_natgas"]
BENCH = {"hourly_btc": "edge too thin for the risk: about +0.5c per $1 on the trade record, -0.8c on her real bets, and one bad "
                       "hour can cost 16% of the pool (12-26 review; she keeps practising on Training)"}
FOREVER = "9999-12-31T00:00:00+00:00"

led = Ledger(os.environ["DATABASE_URL"], "real", shared=True)
led.refresh_season()
policy = hr.load_policy(led)
for k, v in POOL.items():
    print(f"pool.{k}: {policy['pool'].get(k)} -> {v}")
    policy["pool"][k] = v
for k, v in POLICY.items():
    print(f"{k}: {policy.get(k)} -> {v}")
    policy[k] = v
if APPLY:
    hr.save_policy(led, policy)

for row in led.employee_rows():
    rec = hr.EmployeeRecord.from_row(row)
    if rec.key in ASSOCIATE and rec.level != 1:
        print(f"{rec.key}: {hr.level_title(rec.level)} -> Associate")
        detail = {"action": "re-leveled", "from": hr.level_title(rec.level), "to": "Associate",
                  "why": "everyone bets the same: the records can't tell the coins apart"}
        rec.level = 1
    elif rec.key in BENCH and not (rec.status == "suspended" and rec.suspended_until == FOREVER):
        print(f"{rec.key}: {rec.status} -> benched until further notice")
        detail = {"action": "suspended", "until": "indefinitely", "why": BENCH[rec.key]}
        rec.status, rec.suspended_until = "suspended", FOREVER
    else:
        continue
    if APPLY:
        led.upsert_employee(rec.to_row())
        led.record_event("hr", detail, strategy=rec.key)
print("saved" if APPLY else "nothing written: add --apply to save")
