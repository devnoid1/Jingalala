"""Welcome-flow answers: validated choices, saved step by step, one row per user."""
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.jobify.services import onboarding as ob
from src.models import Base, ResumeTask, User


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()
    engine.dispose()


def make_user(db, n=1):
    u = User(email=f"o{n}@example.com", hashed_password="x", credits_balance=50, is_active=True)
    db.add(u)
    db.commit()
    return u


def test_nothing_saved_yet_reads_as_empty_and_incomplete(db):
    out = ob.get(db, make_user(db))
    assert out["completed"] is False and out["answers"]["stage"] is None and out["answers"]["roles"] == [] and out["freeImport"] is True


def test_answers_save_step_by_step_and_complete_once(db):
    u = make_user(db)
    ob.save(db, u, ob.Answers(stage="active"))
    out = ob.save(db, u, ob.Answers(stage="active", level="senior", roles=["Backend Engineer"]), completed=True)
    assert out["completed"] is True and out["answers"]["level"] == "senior"
    first = db.query(ob.UserOnboarding).one().completed_at
    ob.save(db, u, ob.Answers(stage="urgent"))
    row = db.query(ob.UserOnboarding).one()
    assert row.completed_at == first and ob.get(db, u)["answers"]["stage"] == "urgent"      # completion is sticky


def test_free_text_is_trimmed_deduplicated_and_capped():
    a = ob.Answers(roles=["  Backend   Engineer ", "backend engineer", "x" * 200, "A", "B", "C", "D"], locations=["Pune", "pune", ""])
    assert a.roles[0] == "Backend Engineer" and len(a.roles) == 5 and len(a.roles[1]) == 60
    assert a.locations == ["Pune"]


def test_priorities_keep_the_first_three_and_drop_repeats():
    assert ob.Answers(priorities=["salary", "salary", "growth", "balance", "mission"]).priorities == ["salary", "growth", "balance"]


@pytest.mark.parametrize("bad", [{"stage": "whenever"}, {"workModes": ["moon"]}, {"hoursPerWeek": "all day"}, {"priorities": ["fame"]}])
def test_only_known_choices_are_accepted(bad):
    with pytest.raises(ValidationError):
        ob.Answers(**bad)


def test_answers_are_per_user_and_the_free_import_gift_is_per_user(db):
    a, b = make_user(db, 1), make_user(db, 2)
    ob.save(db, a, ob.Answers(stage="explore"))
    assert ob.get(db, b)["answers"]["stage"] is None
    db.add(ResumeTask(user_id=a.id, kind="import", status="done", credits_charged=0))
    db.commit()
    assert ob.get(db, a)["freeImport"] is False and ob.get(db, b)["freeImport"] is True
