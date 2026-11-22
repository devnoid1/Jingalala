"""NET-18 (first slice): "people you know here" on jobs. Counts only, exact employer matching, never touches match scores."""

import pytest

from src.core.models import Job, NetworkPerson
from src.core.models.network import NetworkCompanyAlias
from tests.test_network_directory import PREFIX, app, client, db, seeded  # noqa: F401  (shared fixtures)

URL = f"{PREFIX}/jobs/known"


@pytest.fixture
def jobs(db, seeded):  # noqa: F811
    alice, bob = seeded
    rows = [Job(job_id=f"kb-{n}", title="Engineer", company=company) for n, company in
            enumerate(["Newest Employer", "NEWEST  employer", "IBM", "Nobody Inc", "Northwind"])]
    db.add_all(rows)
    db.add_all([NetworkPerson(user_id=alice.id, name="Ibm Person", company="International Business Machines Corporation"),
                NetworkPerson(user_id=alice.id, name="Nw One", company="Northwind Traders"),
                NetworkPerson(user_id=bob.id, name="Bob At Nobody", company="Nobody Inc"),
                NetworkCompanyAlias(user_id=alice.id, first_name="Northwind", second_name="Northwind Traders",
                                    first_key="northwind", second_key="northwind traders")])
    db.commit()
    return alice, bob, rows


@pytest.mark.asyncio
async def test_counts_use_exact_employer_names_and_aliases_and_stay_private(app, db, jobs, supabase_auth):  # noqa: F811
    _, _, rows = jobs
    newest, newest_spaced, ibm, nobody, northwind = rows
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        response = await api.post(URL, headers=headers, json={"jobIds": [j.id for j in rows]})
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        counts = response.json()["counts"]
        assert counts == {str(newest.id): 1, str(ibm.id): 1, str(northwind.id): 1}
        # Same folding as the Network page's company filter, so the badge and the list it links to always agree.
        assert str(newest_spaced.id) not in counts
        assert str(nobody.id) not in counts                                        # Bob's contact is not Alice's
        assert "Person" not in response.text and "Nw One" not in response.text      # counts, never names
        bob = (await api.post(URL, headers=supabase_auth.headers("bob", "bob@example.test"), json={"jobIds": [nobody.id, ibm.id]})).json()
        assert bob == {"counts": {str(nobody.id): 1}}
        assert (await api.post(URL, headers=headers, json={"jobIds": []})).json() == {"counts": {}}
        assert (await api.post(URL, headers=headers, json={"jobIds": [999_999]})).json() == {"counts": {}}
        for body in ({"jobIds": list(range(1, 102))}, {"jobIds": [0]}, {"jobIds": ["x"]}, {}):
            assert (await api.post(URL, headers=headers, json=body)).status_code == 422, body
        assert (await api.post(URL, json={"jobIds": [ibm.id]})).status_code == 401


@pytest.mark.asyncio
async def test_the_badge_never_changes_a_job_or_its_match(app, db, jobs, supabase_auth, monkeypatch):  # noqa: F811
    _, _, rows = jobs
    before = [(j.title, j.company) for j in db.query(Job).order_by(Job.id)]
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        await api.post(URL, headers=headers, json={"jobIds": [j.id for j in rows]})
        from src.core.config import settings
        monkeypatch.setattr(settings, "network_enabled", False)
        assert (await api.post(URL, headers=headers, json={"jobIds": [rows[0].id]})).status_code == 404
    assert [(j.title, j.company) for j in db.query(Job).order_by(Job.id)] == before
    source = open("src/jobify/network/service.py", encoding="utf-8").read()
    badge = source[source.index("def known_at_jobs"):source.index("def alias_payload")]
    for word in ("match_score", ".match", "skill", "MatchBar"):                     # résumé fit is never read or written
        assert word not in badge, word
