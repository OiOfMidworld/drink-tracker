"""One-click demo accounts for portfolio visitors.

Each visitor gets their own throwaway account pre-filled with sample data, so they can
click around (and edit freely) without seeing or clobbering anyone else's changes.
Demo accounts can't receive reminder emails and are purged after DEMO_ACCOUNT_TTL.
"""

import random
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, redirect, url_for
from flask_login import current_user, login_user
from werkzeug.security import generate_password_hash

from .models import Entry, JournalEntry, User, db
from .timeutils import local_today

bp = Blueprint("demo", __name__)

DEMO_ACCOUNT_TTL = timedelta(hours=24)
DEMO_HISTORY_DAYS = 120

SAMPLE_CHECKINS = [
    "Quiet night in, cooked dinner and watched a movie. Didn't miss having a drink at all.",
    "Friend's birthday at the bar. Had more than I planned — switching to water earlier next time.",
    "Long week. Had a couple of beers on the porch, felt like the right amount.",
    "Went for a run this morning and felt great. Third dry day in a row.",
    "Work happy hour. Stuck to two and headed home early.",
    "Wedding! Lots of dancing, lots of champagne. Taking it easy for the rest of the week.",
    "Noticed I sleep a lot better on nights I don't drink. Worth remembering.",
    "Game night with the neighbors. Tried a new non-alcoholic IPA — honestly pretty good.",
    "Stressful day; wanted a drink but went for a walk instead.",
    "Dinner out with family. One glass of wine with the meal.",
    "Weekend trip — drank more than usual but had a great time.",
    "Set a goal to keep weekdays dry this month. So far so good.",
]


def _random_drink_count(day, rng):
    weekend = day.weekday() >= 4  # Fri/Sat/Sun
    if weekend:
        return rng.choices([0, 1, 2, 3, 4, 5, 6, 8], weights=[20, 12, 18, 16, 12, 9, 7, 6])[0]
    return rng.choices([0, 1, 2, 3, 4, 5], weights=[55, 18, 14, 7, 4, 2])[0]


def _seed_sample_data(user):
    rng = random.Random()
    today = local_today()
    for offset in range(DEMO_HISTORY_DAYS, 0, -1):
        day = today - timedelta(days=offset)
        if rng.random() < 0.1:  # leave some days unlogged, like a real user would
            continue
        db.session.add(Entry(user_id=user.id, entry_date=day, drink_count=_random_drink_count(day, rng)))

    checkin_days = rng.sample(range(1, DEMO_HISTORY_DAYS + 1), len(SAMPLE_CHECKINS))
    for offset, text in zip(checkin_days, SAMPLE_CHECKINS):
        db.session.add(JournalEntry(user_id=user.id, entry_date=today - timedelta(days=offset), text=text))


def purge_expired_demo_users():
    cutoff = datetime.utcnow() - DEMO_ACCOUNT_TTL
    expired = User.query.filter(
        User.is_demo.is_(True),
        db.or_(User.created_at.is_(None), User.created_at < cutoff),
    ).all()
    for user in expired:
        db.session.delete(user)  # ORM delete so entries/journal entries cascade


@bp.route("/demo", methods=["POST"])
def start_demo():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    purge_expired_demo_users()

    user = User(
        username=f"demo-{secrets.token_hex(4)}",
        # Random, never-shown password: demo accounts are only reachable via this route.
        password_hash=generate_password_hash(secrets.token_urlsafe(32)),
        is_demo=True,
        created_at=datetime.utcnow(),
    )
    db.session.add(user)
    db.session.flush()  # assign user.id for the seeded rows
    _seed_sample_data(user)
    db.session.commit()

    login_user(user)
    return redirect(url_for("main.index"))
