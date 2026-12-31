"""2,000 different test cases, written straight into the tables, for tests about speed and size."""

import json
from random import Random

from sqlalchemy import text
from sqlalchemy.orm import Session

from tms.features.cases.schemas import PRIORITIES, Step
from tms.features.cases.service import search_columns

VERBS = "Open Close Pay Add Remove Change Show Send Return Find Print Export Import Copy Share Rate"
KINDS = "saved expired empty new large second foreign broken hidden shared blocked old damaged"
THINGS = (
    "card cart order product address invoice account password voucher report message filter "
    "coupon receipt parcel review wishlist newsletter profile photo currency language refund "
    "complaint delivery warehouse category discount banner cookie session notification calendar "
    "contract subscription basket gift return label tax country phone size colour brand catalog "
    "supplier barcode printer locker courier pallet shelf aisle scanner till kiosk terminal "
    "fingerprint passkey captcha avatar nickname birthday signature consent sitemap breadcrumb "
    "carousel tooltip sidebar footer heading thumbnail video subtitle podcast survey poll forum "
    "badge leaderboard referral affiliate commission payout ledger journal budget forecast line "
    "surcharge deposit instalment mortgage insurance warranty repair spare part manual workshop "
    "technician appointment timetable holiday shift payroll payslip expense mileage hotel "
    "flight luggage passport visa itinerary museum ticket seat venue concert festival backstage "
    "playlist headphone battery charger cable antenna router firewall backup snapshot migration "
    "replica webhook endpoint payload schema checksum certificate"
)
WAYS = (
    "quickly|twice|without a connection|as a guest|on a phone|in another currency|after signing in"
    "|with the keyboard|in a new tab|at midnight|during a sale|before the deadline"
)


def add_many_cases(session: Session, project_id: int, count: int = 2000, length: int = 6) -> None:
    """`length` steps in ordinary sentences each. One in ten is tagged `smoke`, all have an area."""
    random = Random(3)
    verbs, kinds, things = VERBS.split(), KINDS.split(), THINGS.split()

    def noun() -> str:
        # As in real cases, a few words are everywhere and most are rare.
        return things[min(int(random.paretovariate(0.6)) - 1, 10**6) % len(things)]

    def thing() -> str:
        return f"{random.choice(kinds)} {noun()}"

    def way() -> str:
        return random.choice(WAYS.split("|"))

    cases, versions = [], []
    for number in range(1, count + 1):
        title = f"{random.choice(verbs)} a {thing()} {way()}"
        steps = [
            Step(
                action=f"{random.choice(verbs)} the {thing()} {way()}",
                expected=f"The {thing()} is shown, and the {noun()} did not change",
            )
            for _ in range(length)
        ]
        common = {"project": project_id, "key": f"TC-{number}", "title": title}
        cases.append(
            common
            | {"priority": random.choice(PRIORITIES), "day": random.randrange(30)}
            | search_columns(title, "", steps)
        )
        versions.append(common | {"steps": json.dumps([step.model_dump() for step in steps])})
    session.execute(
        text(
            "INSERT INTO test_cases (project_id, key_code, title, priority, kind, status,"
            " is_archived, current_version, revision, created_by_ref, updated_by_ref, updated_at,"
            " search_title, search_body) VALUES (:project, :key, :title, :priority, 'manual',"
            " 'active', false, 1, 1, 'user:1', 'user:1', now() - :day * interval '1 day',"
            " :search_title, :search_body)"
        ),
        cases,
    )
    session.execute(
        text(
            "INSERT INTO test_case_versions (project_id, test_case_id, version, title,"
            " preconditions, steps_json, created_by_ref) SELECT project_id, id, 1, title, '',"
            " CAST(:steps AS jsonb), 'user:1' FROM test_cases"
            " WHERE project_id = :project AND key_code = :key"
        ),
        versions,
    )
    session.execute(
        text(
            "WITH made AS (INSERT INTO tags (project_id, name) SELECT :project, name FROM"
            " (SELECT 'area ' || n AS name FROM generate_series(0, 19) n UNION ALL SELECT 'smoke')"
            " names RETURNING id, name)"
            " INSERT INTO test_case_tags (project_id, test_case_id, tag_id)"
            " SELECT :project, c.id, made.id FROM test_cases c JOIN made"
            " ON made.name = 'area ' || (c.id % 20) OR (made.name = 'smoke' AND c.id % 10 = 0)"
            " WHERE c.project_id = :project"
        ),
        {"project": project_id},
    )
