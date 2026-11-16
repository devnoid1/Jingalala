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


def test_whatsapp_is_optional_normalised_and_validated():
    assert ob.Answers().whatsapp is None and ob.Answers(whatsapp="").whatsapp is None
    assert ob.Answers(whatsapp="+91 98765-43210").whatsapp == "+919876543210"
    for bad in ["9876543210", "+0123456789", "+12", "+91abc98765", "+" + "9" * 16]:
        with pytest.raises(ValidationError):
            ob.Answers(whatsapp=bad)


def test_portfolio_link_gets_a_scheme_and_rejects_junk():
    assert ob.Answers(portfolioUrl="github.com/me").portfolioUrl == "https://github.com/me"
    assert ob.Answers(portfolioUrl="  ").portfolioUrl is None
    for bad in ["not a link", "javascript:alert(1)", "https://user@evil.com", "localhost", "ftp://x.com/a b"]:
        with pytest.raises(ValidationError):
            ob.Answers(portfolioUrl=bad)


def test_terms_timestamp_is_server_stamped_sticky_and_cleared_on_withdrawal(db):
    u = make_user(db)
    out = ob.save(db, u, ob.Answers(acceptedTerms=True, termsAcceptedAt="1999-01-01T00:00:00"))
    stamp = out["answers"]["termsAcceptedAt"]
    assert stamp and not stamp.startswith("1999")                    # a client-sent value is ignored
    assert ob.save(db, u, ob.Answers(acceptedTerms=True))["answers"]["termsAcceptedAt"] == stamp
    assert ob.save(db, u, ob.Answers(acceptedTerms=False))["answers"]["termsAcceptedAt"] is None
    assert ob.save(db, u, ob.Answers())["answers"]["marketingEmails"] is False      # marketing is its own opt-in


def test_company_prefs_are_collapsed_and_capped():
    assert ob.Answers(companyPrefs="  Series A,\n AI   startup ").companyPrefs == "Series A, AI startup"
    assert len(ob.Answers(companyPrefs="x" * 500).companyPrefs) == 300
