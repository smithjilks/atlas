"""Sample business data for a workspace, for the assistant's SQL tool to query.

The same small, fictional company for every workspace, dated relative to today so questions about
"this year" or "overdue" stay true. It is chosen to meet the sample policies: some people have more
unused leave than may be carried over, some claims over 25 euros have no receipt or came in late,
and some major incidents still lack their blameless review.
"""

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from atlas_ai.agent.store import in_workspace

# id, name, team, role, manager, location, years since starting
PEOPLE = [
    (1, "Amara Okafor", "Engineering", "Engineering manager", None, "London", 7),
    (2, "Ben Carter", "Engineering", "Backend engineer", 1, "London", 4),
    (3, "Chen Wei", "Engineering", "Site reliability engineer", 1, "Amsterdam", 3),
    (4, "Dana Kowalski", "Engineering", "Frontend engineer", 1, "Remote", 1),
    (5, "Elif Demir", "Operations", "Operations lead", None, "Amsterdam", 6),
    (6, "Felix Braun", "Operations", "Warehouse coordinator", 5, "Rotterdam", 2),
    (7, "Grace Mensah", "Finance", "Finance manager", None, "London", 5),
    (8, "Hugo Laurent", "Finance", "Accountant", 7, "Paris", 2),
    (9, "Isla Murray", "People", "People partner", None, "London", 3),
    (10, "Jonas Berg", "Sales", "Account executive", 11, "Stockholm", 1),
    (11, "Kavya Iyer", "Sales", "Head of sales", None, "London", 5),
    (12, "Liam O'Brien", "Support", "Support engineer", 5, "Dublin", 2),
]

# person, entitlement, carried over from last year, taken so far this year
LEAVE = [
    (1, 25, 5, 18),
    (2, 25, 3, 9),
    (3, 25, 0, 21),
    (4, 25, 0, 6),
    (5, 25, 5, 24),
    (6, 25, 2, 14),
    (7, 25, 0, 19),
    (8, 25, 4, 11),
    (9, 25, 0, 23),
    (10, 25, 0, 4),
    (11, 25, 5, 20),
    (12, 25, 1, 17),
]

# id, person, days ago spent, days after spending it was claimed, category, euros, receipt, status
EXPENSES = [
    (1, 2, 40, 3, "travel", 186.40, True, "approved"),
    (2, 2, 39, 3, "hotel", 148.00, True, "approved"),
    (3, 3, 35, 2, "meals", 22.50, False, "approved"),
    (4, 10, 33, 45, "travel", 412.80, True, "submitted"),
    (5, 10, 31, 2, "meals", 64.20, False, "submitted"),
    (6, 6, 28, 1, "equipment", 89.99, True, "approved"),
    (7, 11, 25, 4, "hotel", 310.00, True, "approved"),
    (8, 11, 25, 4, "meals", 38.00, False, "submitted"),
    (9, 4, 20, 1, "software", 24.00, False, "approved"),
    (10, 8, 18, 36, "travel", 96.30, True, "submitted"),
    (11, 12, 15, 2, "training", 450.00, True, "approved"),
    (12, 1, 12, 1, "meals", 142.75, True, "approved"),
    (13, 5, 9, 2, "equipment", 1240.00, True, "submitted"),
    (14, 9, 6, 1, "travel", 58.00, False, "submitted"),
    (15, 7, 4, 1, "software", 19.99, False, "approved"),
    (16, 3, 2, 1, "hotel", 175.00, True, "submitted"),
]

# id, title, severity, days ago opened, hours to resolve (None: open), lead,
# days after opening the review was done (None: not done)
INCIDENTS = [
    (1, "Checkout returns 500 for card payments", "SEV1", 52, 3, 3, 4),
    (2, "Search results delayed by up to ten minutes", "SEV2", 44, 20, 2, 9),
    (3, "Login fails for single sign-on customers", "SEV1", 30, 2, 3, None),
    (4, "Invoices emailed twice", "SEV3", 26, 48, 8, None),
    (5, "Warehouse scanners offline at Rotterdam", "SEV2", 19, 6, 6, 3),
    (6, "API rate limits applied to the wrong plan", "SEV2", 12, 30, 2, None),
    (7, "Data export missing the last day of records", "SEV1", 8, 5, 1, None),
    (8, "Support inbox not receiving email", "SEV2", 1, None, 12, None),
]

SCHEMA = """company.people(id, name, team, role, manager_id -> people.id, location, started_on)
company.leave_balances(person_id -> people.id, year, entitlement_days, carried_over_days,
  taken_days)  -- days left = entitlement_days + carried_over_days - taken_days
company.expenses(id, person_id -> people.id, spent_on, submitted_on, category, amount_eur,
  has_receipt, status: submitted | approved | rejected)
company.incidents(id, title, severity: SEV1 | SEV2 | SEV3, opened_at, resolved_at (null while
  open), lead_id -> people.id, review_completed_on (null until the blameless review is done))"""


def load(conninfo: str, tenant_id: UUID, today: date | None = None) -> dict[str, int]:
    """Replaces the workspace's company data with the sample; returns rows per table."""
    today = today or date.today()
    with in_workspace(conninfo, tenant_id) as db:
        db.execute("DELETE FROM company.people")  # cascades; incidents keep no lead
        db.execute("DELETE FROM company.incidents")
        db.cursor().executemany(
            "INSERT INTO company.people VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (tenant_id, i, n, t, r, m, loc, today.replace(year=today.year - y, day=1))
                for i, n, t, r, m, loc, y in PEOPLE
            ],
        )
        db.cursor().executemany(
            "INSERT INTO company.leave_balances VALUES (%s, %s, %s, %s, %s, %s)",
            [(tenant_id, p, today.year, e, c, t) for p, e, c, t in LEAVE],
        )
        db.cursor().executemany(
            "INSERT INTO company.expenses VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    tenant_id,
                    i,
                    p,
                    today - timedelta(days=ago),
                    today - timedelta(days=ago) + timedelta(days=after),
                    category,
                    amount,
                    receipt,
                    status,
                )
                for i, p, ago, after, category, amount, receipt, status in EXPENSES
            ],
        )
        db.cursor().executemany(
            "INSERT INTO company.incidents VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [_incident(tenant_id, today, *row) for row in INCIDENTS],
        )
    return {
        "people": len(PEOPLE),
        "leave_balances": len(LEAVE),
        "expenses": len(EXPENSES),
        "incidents": len(INCIDENTS),
    }


def has_data(conninfo: str, tenant_id: UUID) -> bool:
    with in_workspace(conninfo, tenant_id) as db:
        return db.execute("SELECT EXISTS (SELECT 1 FROM company.people)").fetchone()[0]


def _incident(tenant_id, today, i, title, severity, ago, hours, lead, review_after):
    opened = datetime.combine(today - timedelta(days=ago), time(9, 30), UTC)
    resolved = opened + timedelta(hours=hours) if hours is not None else None
    review = (opened + timedelta(days=review_after)).date() if review_after is not None else None
    return (tenant_id, i, title, severity, opened, resolved, lead, review)
