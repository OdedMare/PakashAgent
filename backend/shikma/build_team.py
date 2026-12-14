"""בונה את מכלול שקמה במערכת משמרות זהב, עם הצוותים האורגניים שלו (D57).

הסקריפט לא משבץ משמרות. הוא פותח במערכת:
  * שבעה צוותים אורגניים, כל אחד עם האנשים והיציאות שלו. המפקד שלו מאשר חופשים ומטלות
  * את מכלול שקמה ואת הסידור המשותף שלו, "סידור שקמה"
  * בסידור: סוגי המשמרות של מובילט, מאייש ודלתא, מי מוסמך לכל עמדה, הכללים והגבולות

את השיבוץ עצמו בונה אחר כך מפקד המכלול מהמסך.

הרצה מתוך קונטיינר ה-backend:
    cd /app/shikma
    python build_team.py --team-password <סיסמה>

רק לראות מה ייבנה, בלי לשלוח:
    python build_team.py --dry-run --out profile.json
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.request

from roster import ROSTER, TEAMS

COMPLEX_NAME = "שקמה"
ALL_DAYS = ["יום ראשון", "יום שני", "יום שלישי", "יום רביעי", "יום חמישי", "יום שישי", "שבת"]
WEEK = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"]

MORNING, NOON, NIGHT = "בוקר", "צהריים", "כונן לילה"
NOON_BREAK, EVENING_BREAK = "כונן הפסקת צהריים", "כונן הפסקת ערב"
# כונן קוגנ: עוד מאייש אחד בכוננות, לצד הכונן הרגיל, בכל ארוחה ובלילה.
KOGNA_NOON, KOGNA_EVENING, KOGNA_NIGHT = "כונן קוגנ צהריים", "כונן קוגנ ערב", "כונן קוגנ לילה"
# שם -> (התחלה, סיום, סוג, משקל עומס). None = ברירת המחדל של המערכת.
# כונן לילה הוא הלילה שאחרי אותו יום, ולכן מתחיל ב-23:59 ולא ב-00:00.
HOURS = {
    MORNING: ("08:00", "16:00", "regular", None),
    NOON_BREAK: ("12:00", "13:00", "on_call", 0.5),
    NOON: ("16:00", "00:00", "regular", None),
    EVENING_BREAK: ("19:00", "20:00", "on_call", 0.5),
    NIGHT: ("23:59", "08:00", "on_call", None),
    KOGNA_NOON: ("12:00", "13:00", "on_call", 0.5),
    KOGNA_EVENING: ("19:00", "20:00", "on_call", 0.5),
    KOGNA_NIGHT: ("23:59", "08:00", "on_call", None),
}
POSTS = {
    "מובילט": [MORNING, NOON, NIGHT],
    "מאייש": [MORNING, NOON_BREAK, KOGNA_NOON, NOON, EVENING_BREAK, KOGNA_EVENING, NIGHT, KOGNA_NIGHT],
    "דלתא": [MORNING, NOON, NIGHT],
}

# העוגן הוא סוף השבוע שבו קבוצה א' סוגרת. בשבת 19/12/2026 סוגרים סבב ב' ותלתון ג'.
CYCLES = {
    "סבב": {"id": "round2", "name": "סבב", "kind": "weekends", "groups": ["א", "ב"],
            "anchor_date": "2026-12-10"},
    "תלתון": {"id": "round3", "name": "תלתון", "kind": "weekends", "groups": ["א", "ב", "ג"],
              "anchor_date": "2026-12-03"},
}
EXITS = {None: "none", "חמשושים": "hamshushim", "יומיות": "daily"}
ROLES = {"מובילט": "מובילט", "מאייש": "מאייש", "דלתא": "דלתא", None: "חייל/ת"}

# עד שתי משמרות לאדם ביום, בלי מינימום מנוחה ביניהן. משמרות חופפות לא משובצות לאותו אדם.
LIMITS = {"max_weekly_hours": 3000, "max_consecutive_days": 12, "min_rest_hours": 0, "max_shifts_per_day": 2}

# העדפה, לא איסור: משובץ/ת רק כשאין מישהו אחר שיכסה.
LAST_RESORT = {"days": ALL_DAYS, "shifts": [], "available": False, "is_hard": False,
               "reason": "משובץ/ת רק כשאין מישהו אחר"}


def shift_name(post: str, kind: str) -> str:
    return f"{post} {kind}"


def build_rules() -> list[dict]:
    rules = []
    for post, kinds in POSTS.items():
        morning = shift_name(post, MORNING)
        nights = [shift_name(post, kind) for kind in (NIGHT, KOGNA_NIGHT) if kind in kinds]
        for night in nights:
            rules += [f"אין לשבץ {morning} אחרי {night}",
                      f"אין לשבץ שני {night} ברצף",
                      f"אין לשבץ {night} לפני יציאה הביתה"]
        # גם לילה מסוג אחד ולמחרת מהסוג השני הם שני לילות ברצף.
        rules += [f"אין לשבץ {a} אחרי {b}" for a in nights for b in nights if a != b]
        rules.append(f"אין לשבץ {morning} בבוקר שבו עולים לבסיס")
    return [{"text": text, "priority": "hard"} for text in rules]


def build_shifts() -> list[dict]:
    shifts = []
    for post, kinds in POSTS.items():
        for kind in kinds:
            start, end, shift_type, weight = HOURS[kind]
            shift = {"name": shift_name(post, kind), "start_time": start, "end_time": end, "days": ALL_DAYS,
                     "headcount": 1, "shift_type": shift_type, "purpose": post, "requires_shift_manager": False}
            if weight is not None:
                shift["load_weight"] = weight
            shifts.append(shift)
    return shifts


def build_person(p: dict) -> dict:
    kind, _, group = (p["exits"] or "").partition(" ")
    return {
        "name": p["name"],
        "role": ROLES[p["post"]],
        "exit_pattern": "cycle:" + CYCLES[kind]["id"] if kind in CYCLES else EXITS[p["exits"]],
        "rotation_group": group,
        "service_type": "reserve" if p["status"] == "מיל" else "standard",
        "rank_group": "officer" if p["status"] == "קצין" else "",
        "counts_toward_staffing": True,
        "is_shift_manager": False,
        "on_duty": p["on"],
        "shift_qualification": "" if p["post"] else "not_relevant",
        "recurring_constraints": [LAST_RESORT] if p["last"] else [],
        "notes": p["notes"],
    }


def build_team(name: str) -> dict:
    """הפרופיל של צוות אורגני: אנשים ויציאות, בלי משמרות."""
    return {
        "workplace": {"name": name, "rotation_mode": "round", "planning_horizon": "שבוע",
                      "operating_days": WEEK, "notes_visual_only": True, "day_cycles": list(CYCLES.values())},
        "shifts": [],
        "employees": [build_person(p) for p in ROSTER if p["team"] == name],
        "rules": [],
        "audit_policy": LIMITS,
    }


def build_schedule(name: str) -> dict:
    """הסידור המשותף. את האנשים עצמם המערכת מביאה מהצוותים, וכאן רק מי מוסמך למה."""
    return {
        "workplace": {"name": f"סידור {name}", "planning_horizon": "שבוע", "operating_days": WEEK,
                      "notes_visual_only": True},
        "shifts": build_shifts(),
        "employees": [{"name": p["name"], "eligible_shifts": [shift_name(p["post"], k) for k in POSTS[p["post"]]]}
                      for p in ROSTER if p["post"]],
        "rules": build_rules(),
        "audit_policy": LIMITS,
    }


class Server:
    """קריאות ל-API עם cookie אחד, כמו דפדפן."""

    def __init__(self, url: str):
        self._base = url.rstrip("/")
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method: str, path: str, body: dict | None = None) -> dict | list:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self._base + path, data=data, method=method,
                                         headers={"Content-Type": "application/json"})
        try:
            with self._opener.open(request) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            sys.exit("%s %s נכשל (%d): %s" % (method, path, error.code, error.read().decode("utf-8", "replace")))
        except urllib.error.URLError as error:
            sys.exit(f"אין חיבור לשרת ב-{self._base}: {error.reason}")


def send(server: Server, name: str, admin_password: str, team_password: str, commander_password: str) -> None:
    server.call("POST", "/api/admin/login", {"password": admin_password})
    taken = {team.get("name") for team in server.call("GET", "/api/admin/teams")}
    if any(row.get("name") == name for row in server.call("GET", "/api/admin/complexes")):
        sys.exit(f"כבר קיים מכלול בשם '{name}'. לא נפתח דבר; אפשר לבחור שם אחר עם --name.")
    if taken & set(TEAMS):
        sys.exit("כבר קיימים צוותים בשם %s. לא נפתח דבר." % ", ".join(sorted(taken & set(TEAMS))))

    teams = {}
    for team in TEAMS:
        teams[team] = server.call("POST", "/api/admin/teams", {"name": team, "password": team_password})["id"]
        print(f"נפתח הצוות '{team}'")
    ids = list(teams.values())
    opened = server.call("POST", "/api/admin/complexes", {
        "name": name, "password": commander_password, "team_ids": ids, "organic_team_ids": ids})
    print(f"נפתח המכלול '{name}'")

    for team, team_id in teams.items():
        server.call("POST", "/api/workspace/login", {"team_id": team_id, "password": team_password})
        server.call("PUT", "/api/profile", build_team(team))
    server.call("POST", "/api/workspace/logout")

    complex_id = opened.get("id") or next(
        row["id"] for row in server.call("GET", "/api/admin/complexes") if row["name"] == name)
    server.call("POST", "/api/complex/login", {"complex_id": complex_id, "password": commander_password})
    pool = next(team for team in server.call("GET", "/api/complex/me")["teams"] if team.get("pool"))
    server.call("POST", f"/api/complex/teams/{pool['id']}/enter")
    server.call("PUT", "/api/profile", build_schedule(name))
    print(f"הוגדר '{pool['name']}'\n")
    print("כניסת מפקד המכלול: במסך הכניסה בוחרים מכלול, ואז 'כניסה לניהול' ב'סידור %s'." % name)
    print("כניסת מפקד צוות: בוחרים את הצוות במסך הכניסה ומזינים את סיסמת הצוותים.")


def report(name: str) -> None:
    schedule = build_schedule(name)
    print(f"מכלול: {name}\n\nמשמרות: {len(schedule['shifts'])}")
    for s in schedule["shifts"]:
        print(f"  {s['name']:26} {s['start_time']}-{s['end_time']}")
    print(f"\nאנשים: {len(ROSTER)}")
    for team in TEAMS:
        people = [p for p in ROSTER if p["team"] == team]
        print(f"  {team} ({len(people)})")
        for p in people:
            extra = [p["exits"] or "בלי יציאות קבועות", p["status"], p["post"] or "לא משובץ למשמרות"]
            extra += ["רק כשאין אחר"] * p["last"] + ["כבוי"] * (not p["on"])
            print(f"    {p['name']:16} " + " · ".join(extra))
    print(f"\nכללים קבועים: {len(schedule['rules'])}")
    for rule in schedule["rules"]:
        print(f"  {rule['text']}")


def main() -> int:
    ap = argparse.ArgumentParser(description="בניית מכלול שקמה")
    ap.add_argument("--url", default="http://localhost:8000", help="כתובת ה-backend (מתוך הקונטיינר: localhost:8000)")
    ap.add_argument("--admin-password",
                    default=os.environ.get("PAKASH_ADMIN_PASSWORD") or os.environ.get("PAKASH_SETTINGS_PASSWORD") or "010802",
                    help="סיסמת קונסולת המפעיל (/admin)")
    ap.add_argument("--team-password", help="הסיסמה של מפקדי הצוותים האורגניים")
    ap.add_argument("--commander-password", help="הסיסמה של מפקד המכלול (ברירת מחדל: כמו --team-password)")
    ap.add_argument("--name", default=COMPLEX_NAME, help="שם המכלול")
    ap.add_argument("--dry-run", action="store_true", help="רק להדפיס מה ייבנה, בלי לשלוח לשרת")
    ap.add_argument("--out", help="לשמור את כל הפרופילים לקובץ JSON")
    args = ap.parse_args()

    report(args.name)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"teams": {team: build_team(team) for team in TEAMS}, "schedule": build_schedule(args.name)},
                      f, ensure_ascii=False, indent=2)
        print(f"\nנשמר: {args.out}")
    if args.dry_run:
        return 0
    if not args.team_password:
        sys.exit("חסר --team-password (הסיסמה של מפקדי הצוותים)")
    print()
    send(Server(args.url), args.name, args.admin_password, args.team_password,
         args.commander_password or args.team_password)
    return 0


if __name__ == "__main__":
    sys.exit(main())
