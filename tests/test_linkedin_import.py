"""LinkedIn data-export import: deterministic, free, nothing invented, safe against hostile ZIPs."""
import io
import zipfile

import pytest

from src.jobify.services import linkedin_import as li
from src.jobify.services.resume_import import ResumeError


def make_zip(files: dict[str, str], prefix: str = "") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(prefix + name, body)
    return buf.getvalue()


EXPORT = {
    "Profile.csv": 'First Name,Last Name,Maiden Name,Address,Birth Date,Headline,Summary,Industry,Zip Code,Geo Location,Twitter Handles,Websites,Instant Messengers\n'
                   'Jane,Doe,,,,Backend engineer,"Builds fast, reliable APIs.",Software,,"Pune, India",,"[PERSONAL:https://jane.example.com]",\n',
    "Positions.csv": 'Company Name,Title,Description,Location,Started On,Finished On\n'
                     'Northwind,Backend Engineer,"- Cut API latency by 40%\n- Led a team of 4","Pune, India",Jan 2020,\n'
                     'Initech,Developer,Wrote reports,Remote,Jun 2017,Dec 2019\n',
    "Education.csv": "School Name,Start Date,End Date,Notes,Degree Name,Activities\nPune University,2013,2017,,B.Tech Computer Science,\n",
    "Skills.csv": "Name\nPython\nFastAPI\npython\n",
    "Certifications.csv": "Name,Url,Authority,Started On,Finished On,License Number\nAWS Cloud Practitioner,,Amazon,Mar 2022,,\n",
    "Languages.csv": "Name,Proficiency\nEnglish,Native or bilingual proficiency\n",
    "Projects.csv": "Title,Description,Url,Started On,Finished On\nSide project,A tool,https://example.com/p,2021,2022\n",
    "Email Addresses.csv": "Email Address,Confirmed,Primary,Updated On\nold@example.com,Yes,No,2020\njane@example.com,Yes,Yes,2024\n",
}


def test_reads_every_section_from_the_users_own_cells():
    r = li.read_export(make_zip(EXPORT))
    p = r.profile
    assert p.basics.name == "Jane Doe" and p.basics.headline == "Backend engineer" and p.basics.email == "jane@example.com"
    assert p.basics.city == "Pune, India" and p.basics.website == "https://jane.example.com"
    assert [s.name for s in p.skills] == ["Python", "FastAPI"]                       # duplicates collapse
    cur, old = p.experience
    assert cur.current and cur.end == "" and cur.bullets == ["Cut API latency by 40%", "Led a team of 4"]
    assert not old.current and old.start == "Jun 2017" and old.end == "Dec 2019" and old.bullets == ["Wrote reports"]
    assert p.education[0].school == "Pune University" and p.education[0].degree == "B.Tech Computer Science"
    assert p.certifications[0].name == "AWS Cloud Practitioner" and p.certifications[0].issuer == "Amazon"
    assert p.languages[0].name == "English" and p.projects[0].link == "https://example.com/p"
    assert p.basics.phone == "" and p.basics.country == "" and p.basics.linkedin == ""     # not in the export: stays empty


def test_works_from_a_folder_inside_the_zip_and_ignores_unknown_files():
    r = li.read_export(make_zip({**EXPORT, "messages.csv": "secret,stuff\n1,2\n"}, prefix="Basic_LinkedInDataExport/"))
    assert r.profile.basics.name == "Jane Doe" and "messages" not in r.found


def test_skips_a_notes_preamble_before_the_header():
    files = {"Positions.csv": 'Notes:\n"some explanation"\n\nCompany Name,Title,Description,Location,Started On,Finished On\nAcme,Dev,,,2020,2021\n',
             "Profile.csv": "First Name,Last Name,Headline,Summary\nA,B,,\n"}
    assert li.read_export(make_zip(files)).profile.experience[0].company == "Acme"


def test_warns_instead_of_inventing_when_parts_are_missing():
    r = li.read_export(make_zip({"Skills.csv": "Name\nGo\n"}))
    assert r.profile.experience == [] and any("Positions.csv" in w for w in r.warnings) and any("name" in w.lower() for w in r.warnings)
    r2 = li.read_export(make_zip({"Profile.csv": "First Name,Last Name,Headline,Summary\nA,B,,\n",
                                  "Positions.csv": "Company Name,Title,Description,Location,Started On,Finished On\nAcme,Dev,,,2020,\n"}))
    assert any("no descriptions" in w for w in r2.warnings)


@pytest.mark.parametrize("kind,status", [("empty", 422), ("pdf", 415), ("garbage", 422), ("no-files", 422), ("too-big", 413)])
def test_rejects_bad_uploads_with_a_reason(kind, status):
    data = {"empty": lambda: b"", "pdf": lambda: b"%PDF-1.4 not a zip", "garbage": lambda: b"PKgarbage",
            "no-files": lambda: make_zip({"readme.txt": "hi"}), "too-big": lambda: b"PK" + b"0" * li.MAX_ZIP_BYTES}[kind]()
    with pytest.raises(ResumeError) as e:
        li.read_export(data)
    assert e.value.status == status


def test_a_zip_bomb_is_refused_before_it_is_read():
    bomb = make_zip({"Positions.csv": "Company Name,Title\n" + "A,B\n" * 1_500_000})   # compresses small, expands past the cap
    assert len(bomb) < li.MAX_ZIP_BYTES
    with pytest.raises(ResumeError) as e:
        li.read_export(bomb)
    assert e.value.status == 413


def test_row_count_is_capped():
    rows = "Name\n" + "".join(f"Skill{i}\n" for i in range(1000))
    assert len(li.read_export(make_zip({"Skills.csv": rows})).profile.skills) == li.MAX_ROWS
