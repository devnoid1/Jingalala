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


@pytest.mark.asyncio
async def test_sorting_jobs_by_people_you_know_keeps_match_scores_and_follows_the_directory(app, db, jobs, supabase_auth, monkeypatch):  # noqa: F811
    from datetime import datetime, timedelta

    alice, _, rows = jobs
    for n, job in enumerate(rows):                          # newest first in the catalog: Northwind, Nobody, IBM, spaced, Newest
        job.fetched_at = datetime.utcnow() - timedelta(minutes=10 - n)
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        async def listing(sort):
            response = await api.get("/api/jobs", headers=headers, params={"sort": sort, "pageSize": 50})
            assert response.status_code == 200, response.text[:200]
            return [(item["id"], item["match"]) for item in response.json()["items"] if item["company"] in {j.company for j in rows}]
        by_match = await listing("match")
        by_network = await listing("network")
        assert sorted(by_match) == sorted(by_network)                               # same jobs, same match % each
        known_first = {str(rows[0].id), str(rows[2].id), str(rows[4].id)}           # Newest Employer, IBM, Northwind
        assert {job_id for job_id, _ in by_network[:3]} == known_first
        # adding a contact at "Nobody Inc" moves it up straight away (the cached ranking follows the directory)
        await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": "New Friend One", "company": "Nobody Inc"})
        created = await api.post(f"{PREFIX}/contacts", headers=headers, json={"name": "New Friend Two", "company": "Nobody Inc"})
        assert (await listing("network"))[0][0] == str(rows[3].id)
        from src.jobify.network.service import directory_version
        before_edit = directory_version(db, alice)
        edit = await api.patch(f"{PREFIX}/contacts/{created.json()['id']}", headers=headers, json={"company": "IBM"})
        assert edit.status_code == 200
        assert directory_version(db, alice) != before_edit
        assert (await listing("network"))[0][0] == str(rows[2].id)
        from src.core.config import settings
        monkeypatch.setattr(settings, "network_enabled", False)
        assert (await api.get("/api/jobs", headers=headers, params={"sort": "network"})).status_code == 422
        assert (await api.get("/api/jobs", headers=headers, params={"sort": "match"})).status_code == 200


@pytest.mark.asyncio
async def test_network_sort_applies_the_sector_filter(app, db, jobs, supabase_auth):  # noqa: F811
    _, _, rows = jobs
    known, _, outside_sector, unknown, _ = rows
    known.title = unknown.title = "Sector fixture finance analyst"
    outside_sector.title = "Sector fixture software engineer"
    db.commit()

    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        response = await api.get("/api/jobs", headers=headers, params={
            "q": "Sector fixture", "sector": "bfsi_audit", "sort": "network",
        })

    assert response.status_code == 200, response.text
    assert [job["id"] for job in response.json()["items"]] == [str(known.id), str(unknown.id)]


@pytest.mark.asyncio
async def test_a_contact_lists_the_owners_applications_at_their_employer(app, db, jobs, supabase_auth):  # noqa: F811
    from src.core.models import Application
    alice, bob, _ = jobs
    ibm_person = db.query(NetworkPerson).filter_by(user_id=alice.id, name="Ibm Person").one()   # employer: International Business Machines Corporation
    db.add_all([Application(user_id=alice.id, company="IBM", position="Engineer", kanban_stage="interview"),
                Application(user_id=alice.id, company="Newest Employer", position="Analyst"),
                Application(user_id=alice.id, company=None, position="No company"),
                Application(user_id=bob.id, company="IBM", position="Bob Secret")])
    db.commit()
    headers = supabase_auth.headers("alice", "alice@example.test")
    async with client(app) as api:
        ibm = (await api.get(f"{PREFIX}/contacts/{ibm_person.id}", headers=headers)).json()["applicationsHere"]
        assert [(a["company"], a["position"], a["stage"]) for a in ibm] == [("IBM", "Engineer", "interview")]   # via the published alias
        newest = (await api.get(f"{PREFIX}/contacts/810002", headers=headers)).json()["applicationsHere"]
        assert [a["position"] for a in newest] == ["Analyst"]
        assert (await api.get(f"{PREFIX}/contacts/810003", headers=headers)).json()["applicationsHere"] == []   # no employer
        assert "Bob Secret" not in (await api.get(f"{PREFIX}/contacts/{ibm_person.id}", headers=headers)).text


@pytest.mark.asyncio
async def test_founders_companies_show_counts_of_saved_contacts_for_the_owner_only(app, db, jobs, supabase_auth):  # noqa: F811
    from src.core.models import PortfolioCompany, VCFirm
    alice, bob, _ = jobs
    firm = VCFirm(name="Example Ventures", slug="example-ventures")
    db.add(firm)
    db.flush()
    ibm = PortfolioCompany(vc_firm_id=firm.id, name="IBM", slug="ibm")
    nobody = PortfolioCompany(vc_firm_id=firm.id, name="Nobody Inc", slug="nobody")
    unknown = PortfolioCompany(vc_firm_id=firm.id, name="Fresh Startup", slug="fresh")
    db.add_all([ibm, nobody, unknown])
    db.commit()
    url = f"{PREFIX}/companies/known"
    async with client(app) as api:
        alice_view = await api.post(url, headers=supabase_auth.headers("alice", "alice@example.test"), json={"companyIds": [ibm.id, nobody.id, unknown.id]})
        assert alice_view.status_code == 200 and alice_view.headers["Cache-Control"] == "no-store"
        assert alice_view.json() == {"counts": {str(ibm.id): 1}}                  # via the published IBM alias; Bob's contact excluded
        bob_view = await api.post(url, headers=supabase_auth.headers("bob", "bob@example.test"), json={"companyIds": [ibm.id, nobody.id]})
        assert bob_view.json() == {"counts": {str(nobody.id): 1}}
        assert (await api.post(url, headers=supabase_auth.headers("alice", "alice@example.test"), json={"companyIds": list(range(1, 102))})).status_code == 422
        assert (await api.post(url, json={"companyIds": [ibm.id]})).status_code == 401
