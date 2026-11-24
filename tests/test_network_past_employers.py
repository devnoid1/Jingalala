"""NET-18: saved contacts at companies on the user's résumé. Exact employer names only, labelled as such, owner-scoped."""

import pytest

from src.core.models import NetworkPerson, ResumeProfile
from src.jobify.resume.tailoring.profile import Basics, Experience, Profile
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)

URL = f"{PREFIX}/past-employers"


def resume(*roles):
    return Profile(basics=Basics(name="Alice Example"), experience=[
        Experience(id=f"e{n}", role="Engineer", company=company, start=start, end=end, current=current, bullets=["Did things."])
        for n, (company, start, end, current) in enumerate(roles)]).model_dump_json()


@pytest.mark.asyncio
async def test_contacts_now_or_earlier_at_a_resume_employer_are_listed_with_how_they_matched(app, db, seeded, supabase_auth):  # noqa: F811
    alice, bob = seeded
    db.add(ResumeProfile(user_id=alice.id, data=resume(("Newest Employer", "2023", "", True), ("Earlier Employer", "2018", "2020", False),
                                                       ("earlier employer", "2016", "2017", False), ("Nowhere Co", "2014", "2015", False))))
    db.add(NetworkPerson(user_id=bob.id, name="Bob Side", company="Earlier Employer"))
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        response = await api.get(URL, headers=headers)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    data = response.json()
    assert data["hasResume"] is True
    by_company = {e["company"]: e for e in data["employers"]}
    assert set(by_company) == {"Newest Employer", "Earlier Employer"}              # duplicates and empty matches dropped
    newest = by_company["Newest Employer"]
    assert newest["current"] is True and [(p["name"], p["seenAt"]) for p in newest["people"]] == [("Current Name", "current")]
    earlier = by_company["Earlier Employer"]
    assert [(p["name"], p["seenAt"], p["company"]) for p in earlier["people"]] == [("Current Name", "earlier", "Newest Employer")]
    assert "Bob Side" not in response.text


@pytest.mark.asyncio
async def test_no_resume_means_nothing_to_match_and_the_flag_hides_it(app, db, seeded, supabase_auth, monkeypatch):  # noqa: F811
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        assert (await api.get(URL, headers=headers)).json() == {"employers": [], "hasResume": False}
        from src.core.config import settings
        monkeypatch.setattr(settings, "network_enabled", False)
        assert (await api.get(URL, headers=headers)).status_code == 404
        assert (await api.get(URL)).status_code in (401, 404)
