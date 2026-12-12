# Non-tech job catalog audit and runbook

## Sector quality and confirmed coverage

Classify the vacancy by its occupation and track employer industry separately. A financial analyst at a software company belongs in finance. A backend engineer at a bank belongs in tech. Use title evidence for sector filters, keep ambiguous titles available in All roles, and show an honest empty state when a sector has no matches.

The original directory contained 6,089 rows. Of these, 5,038 were generated regional variants, 486 were generated seed entries with inferred domains, 463 were Nifty identity rows with inferred domains, and 102 were hand-curated entries. The file had zero per-record verification dates or evidence links. The larger 6,624 runtime count also included mixed-industry index entries. These counts describe directory rows. [Original PR](https://github.com/devnoid1/Jingalala/pull/156)

The replacement starts with eight reviewed employer groups, eight employer-published leadership records with explicit scopes, and 14 India postings checked against their original sources on Dec 8, 2026. A follow-up dry run checked the same eight feeds and confirmed 58 active vacancies. Sector matches included 16 hospitality, 14 construction and testing, 10 finance and audit, 10 logistics and FMCG, seven manufacturing, and two healthcare postings. One posting matched two sectors. This is a point-in-time source sample from a run with zero database writes. [Reviewed registry](../src/company_sources/registries/nontech_verified.json)

## Crawler and production checks

The verified crawler reads reviewed public employer feeds, checks posting identity, India location and active public status at the source, and uses the shared catalog store. The worker refreshes catalog facets and the ranking cache when postings are added, closed or reopened. Unavailable or inconclusive responses remain unconfirmed. Run this command to sample feeds without persisting jobs.

```sh
python -m src.cli crawl-nontech --dry-run --limit 8 --concurrency 2
```

- **Google VM.** The Dec 8 production deploy put `6295acb` on the worker and reported `jobify-worker` and `jobify-beat` online at 16:45 IST. The dedicated non-tech crawl is scheduled daily at 10:15 and 22:15 IST. Direct worker logs and crawl completion remain unverified with the available access. [Worker deploy](https://github.com/devnoid1/Jingalala/actions/runs/48047854739)
- **Vercel.** The API and web deployments finished at 16:47 IST on the same commit and passed their checks. The live Mumbai API reported its database and VM-hosted Redis ready. This probes connectivity. The crawler runs on the Google VM, with outcomes in worker logs. The authenticated catalog-runs endpoint reports shared catalog refreshes. [Vercel deploy](https://github.com/devnoid1/Jingalala/actions/runs/48048031620) · [Readiness](https://api.jingalala.work/readyz) · [Vercel runtime logs](https://vercel.com/docs/logs/runtime)

## Measuring additions over 10 and 15 days

Use a read-only production query and one as-of instant for both rolling windows. `jobs.fetched_at` serves as the intake proxy. The main catalog store preserves it, while legacy paths can refresh it, so it cannot establish exact first insertion for older records. The report includes closed postings in the historical total, counts each stored posting once, and shows the active subset separately. `posted_date` is the employer publication date. The report groups `occupation_kind(title)` into tech, non-tech and unclassified and expresses the window boundaries in IST.

With an authorized PostgreSQL `DATABASE_URL` already in the environment, run `python -m scripts.catalog_intake_audit`. The command uses a read-only transaction and emits aggregate counts. The Vercel account available during the audit had access to a personal team and could not open Jingalala’s production project, so the review could verify deployment and readiness while the production intake totals remained unavailable.

## Boolean discovery and permitted sources

The Dec 8 read-only benchmark tested 117 configured public endpoints. Of those, 115 answered HTTP 200 and 108 returned postings. On 12,969 sampled rows, including first-page samples where capped, 1,757 matched at least one title hypothesis across 85 feeds. The tested rule groups phrase alternatives with OR and excludes intern, internship and software. Country is a separate structured filter. In the 13-feed SmartRecruiters India slice, lowercase `country=in` yielded 606 sampled rows across 12 nonempty feeds, including 67 title matches. Title matches are hypotheses for review. [Greenhouse](https://docs.greenhouse.io/job-board.html) · [Lever](https://github.com/lever/postings-api) · [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) · [SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api)

Use Google to discover links and verify each result against the employer posting. A trial supplier-quality search surfaced a relevant title whose posting located the job in Nanjing. Google Custom Search JSON API is closed to new customers, with transition due Jan 1, 2027. Cloud Talent Solution searches the caller's indexed inventory. Public read access and redistribution permissions are separate checks before adding a feed. [Google Search operators](https://support.google.com/websearch/answer/2466433) · [Sample posting](https://jobs.smartrecruiters.com/BoschGroup/744000162426081-supplier-quality-engineer-ma) · [Custom Search](https://developers.google.com/custom-search/v1/overview) · [Cloud Talent Solution](https://docs.cloud.google.com/talent-solution/job-search/docs/search)

| Tool | Maintenance and best use |
| --- | --- |
| [JobSpy](https://github.com/speedyapply/JobSpy/releases/tag/v1.5.0) | v1.5.0 in Nov 2026. Evaluate per adapter. Provider access terms still apply. |
| [Scrapy](https://github.com/scrapy/scrapy/releases/tag/2.20.0) | v2.20.0 in Nov 2026. Use for approved HTML sources with robots and request-rate controls. |
| [extruct](https://github.com/scrapinghub/extruct) | Repository activity in Oct 2026. Extract structured posting markup and verify employer ownership, location and status separately. |
| [Feedparser](https://github.com/kurtmckee/feedparser/releases/tag/v6.0.14) | v6.0.14 in Jul 2026. Use the existing dependency for approved RSS feeds. |
| [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz/releases/tag/v3.14.7-1) | v3.14.7-1 in Dec 2026. Propose duplicate employer candidates and confirm identity with domain and source evidence. |

## Pilot expansion

Pilot manufacturing and construction clusters with employer partners and local trade schools. Give candidates a canonical opening with worksite, shift, commute, pay when published, and required credentials such as ITI or NDT. Offer opt-in local-language alerts and recruiter shortlists with candidate-consented evidence and human review. Track source-confirmed openings, closure lag and interview rate by role and locality before promoting another batch. [National Career Service](https://ncs.gov.in/)

Use established recruiter workflows as benchmarks. Naukri offers resume search, LinkedIn distributes partner job postings, Indeed supports screening questions, and Apna serves local hiring. Jingalala’s pilot can test whether current employer links and trade-specific qualification evidence improve time to shortlist and interview conversion in each cluster. [Naukri Resdex](https://recruit.naukri.com/recruit/resume-database-access-resdex), [LinkedIn Job Posting API](https://learn.microsoft.com/en-us/linkedin/talent/job-postings/api/overview), [Indeed screening](https://in.indeed.com/hire/resources/howtohub/how-screener-questions-work), [Apna](https://apna.co/)
