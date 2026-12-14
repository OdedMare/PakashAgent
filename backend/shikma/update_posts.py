"""עדכון מכלול שקמה שכבר קיים במערכת: מובילת -> מובילט, וכונני קוגנ למאייש.

הסקריפט נוגע רק במה שהשתנה, ושומר כל דבר אחר שמפקד המכלול ערך בינתיים.
הוא עובר דרך אותו שירות של מסך ההגדרות, ולכן שינוי השם חל גם על שיבוצים ועל
אילוצים ששמורים. אפשר להריץ אותו שוב: מה שכבר עודכן לא משתנה.

    docker compose exec backend python shikma/update_posts.py [--dry-run]
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from build_team import COMPLEX_NAME, NIGHT, build_rules, build_shifts, shift_name  # noqa: E402

from app.bl.profile_service import ProfileService  # noqa: E402
from app.common.actor import acting_as  # noqa: E402
from app.common.config import Settings  # noqa: E402
from app.common.runtime_settings.runtime_settings_store import RuntimeSettingsStore  # noqa: E402
from app.dal.database import close_pool  # noqa: E402
from app.dal.repository import Repository  # noqa: E402

OLD, NEW = "מובילת", "מובילט"
POST = "מאייש"


def schedule_patch(profile: dict) -> dict:
    """מה לשמור בסידור המשותף, או מילון ריק אם הכול כבר מעודכן."""
    renamed = {row["name"]: row["name"].replace(OLD, NEW)
               for row in profile["shifts"] if OLD in row["name"]}
    shifts = [dict(row, name=renamed.get(row["name"], row["name"]),
                   purpose=row.get("purpose", "").replace(OLD, NEW)) for row in profile["shifts"]]
    have = {row["name"] for row in shifts}
    added = [row for row in build_shifts() if row["purpose"] == POST and row["name"] not in have]
    names = [row["name"] for row in added]

    rules = [dict(rule, text=rule["text"].replace(OLD, NEW)) for rule in profile["rules"]]
    texts = {rule["text"] for rule in rules}
    rules += [rule for rule in build_rules()
              if any(name in rule["text"] for name in names) and rule["text"] not in texts]

    # מי שמוסמך לכונן הלילה של מאייש מוסמך גם לכונני הקוגנ.
    people = [{"name": row["name"], "eligible_shifts": row["eligible_shifts"] + names}
              for row in profile["employees"]
              if names and shift_name(POST, NIGHT) in (row.get("eligible_shifts") or [])]
    if not renamed and not added and rules == profile["rules"]:
        return {}
    # החדשות נכנסות מיד אחרי המשמרות הקיימות של מאייש, לא בסוף הרשימה.
    at = max((i + 1 for i, row in enumerate(shifts) if row["purpose"] == POST), default=len(shifts))
    return {"shifts": shifts[:at] + added + shifts[at:], "rules": rules, "employees": people, "renamed_shifts": renamed}


def main() -> int:
    ap = argparse.ArgumentParser(description="עדכון העמדות של מכלול שקמה")
    ap.add_argument("--name", default=COMPLEX_NAME, help="שם המכלול")
    ap.add_argument("--dry-run", action="store_true", help="רק להדפיס מה ישתנה")
    args = ap.parse_args()

    repository = Repository(RuntimeSettingsStore(Settings()))
    service = ProfileService(repository)
    found = [row for row in repository.list_complexes() if row["name"] == args.name]
    if len(found) != 1:
        sys.exit(f"לא נמצא מכלול אחד בשם '{args.name}'")
    teams = repository.complex_teams(found[0]["id"])
    saves = []
    for team in teams:
        profile = service.current(team["id"])
        if team["pool"]:
            patch = schedule_patch(profile)
            saves.append((team, profile, patch))
        elif team["access"] == "organic":
            people = [dict(row, role=NEW) if row.get("role") == OLD else row for row in profile["employees"]]
            saves.insert(0, (team, profile, {"employees": people} if people != profile["employees"] else {}))

    # הכול נשמר יחד או שלא נשמר כלום.
    with repository.complex_change(), acting_as("admin"):
        for team, profile, patch in saves:
            if not patch:
                print(f"{team['name']}: כבר מעודכן")
                continue
            print(f"{team['name']}:")
            renamed = patch.get("renamed_shifts", {})
            for old, new in renamed.items():
                print(f"  {old} -> {new}")
            known = {renamed.get(row["name"], row["name"]) for row in profile["shifts"]}
            for row in patch.get("shifts", []):
                if row["name"] not in known:
                    print(f"  נוספה {row['name']} {row['start_time']}-{row['end_time']}")
            print(f"  אנשים: {len(patch['employees'])}")
            if not args.dry_run:
                # הסנכרון של הצוותים מעלה את הגרסה של הסידור, לכן היא נקראת רק עכשיו.
                service.update(team["id"], expected_revision=service.revision(team["id"]), **patch)
    close_pool()
    return 0


if __name__ == "__main__":
    sys.exit(main())
