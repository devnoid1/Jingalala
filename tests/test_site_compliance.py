"""Guards for the public website that payment gateways (Razorpay, Cashfree, Dodo Payments) review.

The site is a React single-page app. Public pages are pre-rendered to static HTML at build time
(jobify/scripts/prerender.mjs) so crawlers that do not run JavaScript can read them, and a few facts shown
there must stay equal to what the server does. `npm run compliance` in jobify/ checks the built pages themselves.
"""
import ast
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEB = REPO / "jobify"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_credit_costs_shown_on_pricing_match_the_server():
    """/pricing lists what each action costs; the server (credit_service.CREDIT_COSTS) decides the real cost."""
    # Read the dict from source instead of importing the service: no DB or app import for a static-file comparison.
    tree = ast.parse((REPO / "src/services/credit_service.py").read_text(encoding="utf-8"))
    CREDIT_COSTS = next(
        ast.literal_eval(node.value) for node in tree.body
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "CREDIT_COSTS"
    )

    src = _read("src/data/plans.js")
    start = src.index("export const CREDIT_COSTS")
    block = src[start:src.index("];", start)]
    shown = {m.group(1): int(m.group(2)) for m in re.finditer(r'id: "(\w+)",[^}]*?credits: (\d+)', block)}
    assert len(shown) >= 4, "could not parse CREDIT_COSTS from plans.js"
    for action, credits in shown.items():
        assert CREDIT_COSTS.get(action) == credits, f"{action}: pricing page says {credits}, server charges {CREDIT_COSTS.get(action)}"


def _public_paths() -> set[str]:
    return set(re.findall(r'path="(/[^"]*)"', _read("src/PublicRoutes.jsx"))) - {"/404"}


def test_every_page_in_seo_is_a_public_route_and_the_other_way_round():
    """data/seo.js drives titles, the sitemap and the pre-render; PublicRoutes.jsx drives what the app serves."""
    seo = set(re.findall(r'path: "(/[^"]*)"', _read("src/data/seo.js")))
    assert seo == _public_paths()
    for required in ("/about", "/contact", "/pricing", "/terms", "/privacy", "/refund", "/support", "/delivery"):
        assert required in seo, f"{required} is a page payment gateways look for"


def _rewrite_regexes(cfg: dict) -> list[re.Pattern]:
    out = []
    for rule in cfg["rewrites"]:
        assert rule["destination"] == "/spa.html"
        src = rule["source"].replace(":path*", ".*")
        out.append(re.compile("^" + re.sub(r":\w+", "[^/]+", src) + "$"))   # :name = one path segment
    return out


def test_vercel_serves_prerendered_pages_and_only_rewrites_client_only_routes():
    """No catch-all rewrite: unknown URLs must reach dist/404.html (a real 404), and every client-only route
    (sign-in, plans, checkout, /app, /demo) must be rewritten to the app shell, or it would 404 in production."""
    cfg = json.loads((WEB / "vercel.json").read_text(encoding="utf-8"))
    root = json.loads((REPO / "vercel.json").read_text(encoding="utf-8"))
    assert root["rewrites"] == cfg["rewrites"] and root.get("cleanUrls") == cfg.get("cleanUrls")
    rules = _rewrite_regexes(cfg)

    client_only = ["/app", "/app/welcome", "/app/resume/123", "/app/applications", "/demo", "/demo/welcome", "/demo/jobs",
                   "/signin", "/login", "/signup", "/plans", "/checkout", "/p/kushall-jain"]
    for path in client_only:
        assert any(r.match(path) for r in rules), f"{path} would 404: add it to the vercel.json rewrites"
    for path in sorted(_public_paths()) + ["/", "/assets/index.js", "/robots.txt", "/sitemap.xml", "/does-not-exist"]:
        assert not any(r.match(path) for r in rules), f"{path} must be served as a file or a real 404, not the app shell"

    # Every top-level client route in App.jsx is covered (a new route added there must get a rewrite too).
    app_paths = set(re.findall(r'path="(/[^"]*)"', _read("src/App.jsx"))) - {"/*"}
    for path in app_paths:
        assert any(r.match(path) for r in rules), f"App.jsx route {path} has no vercel.json rewrite"


def test_backend_redirect_targets_exist_as_routes():
    """Checkout success/cancel and the Gmail OAuth return land on these frontend paths."""
    rules = _rewrite_regexes(json.loads((WEB / "vercel.json").read_text(encoding="utf-8")))
    for path in ("/app/resume", "/plans", "/app/applications"):
        assert any(r.match(path) for r in rules)


def test_robots_points_at_the_sitemap_and_does_not_hide_policy_pages():
    robots = _read("public/robots.txt")
    assert "Sitemap: https://jingalala.work/sitemap.xml" in robots
    for page in ("about", "pricing", "contact", "support", "terms", "privacy", "refund", "delivery"):
        assert not re.search(rf"Disallow:\s*/{page}\b", robots)


def test_node_scripts_can_load_the_business_config():
    """prerender.mjs and check-compliance.mjs import these files directly in Node: they must stay plain ESM."""
    def code(rel: str) -> str:  # without comments, which legitimately explain this very rule
        return re.sub(r"//[^\n]*|/\*.*?\*/", "", _read(rel), flags=re.S)

    for rel in ("src/data/business.js", "src/data/seo.js", "src/data/plans.js"):
        assert "import.meta" not in code(rel), f"{rel} is loaded by Node scripts and cannot use import.meta"
    assert not re.search(r"^import ", code("src/data/business.js"), re.M), "business.js must have no imports"


def test_there_is_no_free_plan_in_the_website_catalog():
    """Owner's decision (2026-11-17): Basic and Pro are the only plans. A free plan would also contradict the pricing copy."""
    src = _read("src/data/plans.js")
    raw = src[src.index("const RAW_PLANS = ["):src.index("export const PLANS")]
    assert re.findall(r'\n    id: "(\w+)"', raw) == ["basic", "pro"]
    assert 'id: "free"' not in src


def test_checkout_requires_and_records_the_no_refund_acknowledgement():
    """All payments are final: the checkout button stays disabled until the box is ticked, and the choice is sent to the server."""
    checkout = _read("src/app/pages/CheckoutPage.jsx")
    assert "non-refundable" in checkout and "!accepted" in checkout and "acceptedPolicy" in checkout
    assert "accepted_policy" in _read("src/services/billingService.js")
    backend = (REPO / "src/services/billing_service.py").read_text(encoding="utf-8")
    assert "accepted_policy" in backend and "NO_REFUND_POLICY_VERSION" in backend


def test_the_no_refund_policy_version_matches_between_site_and_server():
    site = re.search(r'policyVersion: "([^"]+)"', _read("src/data/business.js")).group(1)
    backend = re.search(r'NO_REFUND_POLICY_VERSION = "([^"]+)"', (REPO / "src/services/billing_service.py").read_text(encoding="utf-8")).group(1)
    assert site == backend


def test_the_app_never_says_credits_are_refunded():
    """Credits are restored; money is not refunded. The public demo workspace shows these strings to every visitor."""
    for rel in ("src/app/AtsReview.jsx", "src/app/pages/ResumePage.jsx", "src/app/pages/ChatPage.jsx"):
        text = _read(rel)
        assert not re.search(r"\b[Rr]efunded if\b|credits were refunded", text), f"{rel} tells customers credits are refunded"


def test_no_fabricated_social_proof_or_unfinished_pages_in_source():
    """Dodo lists 'coming soon' offerings as prohibited and every gateway rejects invented reviews."""
    forbidden = re.compile(r"Jingalala Preview|currently in development|Illustrative feedback|jingalala\.app", re.I)
    for path in (WEB / "src").rglob("*.js*"):
        if "/mocks/" in path.as_posix():
            continue
        assert not forbidden.search(path.read_text(encoding="utf-8")), f"{path.relative_to(REPO)} contains placeholder or invented content"
    assert not (WEB / "src/components/Testimonials.jsx").exists()
    assert not (WEB / "src/components/StubPage.jsx").exists()


def test_public_portfolio_route_is_client_only_and_sends_no_analytics():
    """/p/<username> is a candidate's page: the app shell serves it (a vercel rewrite, checked above) and AnalyticsControls skips it,
    so a recruiter reading a candidate's page sees no analytics notice and is not counted."""
    assert 'path="/p/:username"' in _read("src/App.jsx")
    controls = _read("src/components/AnalyticsControls.jsx")
    assert "isPortfolioPath(pathname)" in controls
    assert "!onPortfolio && readyIdentity === identity" in controls and "|| onPortfolio) return null" in controls
    # ...and the analytics client itself is never started there, and API calls from there ask the server to skip analytics
    analytics = _read("src/lib/analytics.js")
    assert "|| isCandidatePage()) return null" in analytics
    client = _read("src/lib/apiClient.js")
    # one per request path (api, apiBlob, apiStream): every fetch the client makes carries the header
    assert client.count("|| isCandidatePage()) && { \"X-Analytics-Disabled\": \"true\" }") == client.count("await fetch(") == 3
    page = _read("src/components/PortfolioPublicPage.jsx")
    assert "portfolioService.getPublic" in page and "trackEvent" not in page and "trackPageView" not in page


def test_portfolio_motion_and_3d_are_lazy_and_stay_out_of_the_main_chunks():
    """GSAP (~45 KB gzipped) and three.js (~130 KB gzipped) are only ever dynamic imports, loaded on a capable device that allows motion;
    the entry chunk (analytics, API client, controls) must not pull in the large portfolio helper module either (size budget)."""
    view = _read("src/components/PortfolioView.jsx")
    assert not re.search(r'^import .* from "(gsap|three)', view, re.M)
    assert 'import("../lib/portfolioScene.js")' in view and 'import("../lib/portfolioMotion.js")' in view
    motion, scene = _read("src/lib/portfolioMotion.js"), _read("src/lib/portfolioScene.js")
    assert 'import("gsap")' in motion and 'import("gsap/ScrollTrigger")' in motion
    assert not re.search(r'^import .* from "gsap', motion, re.M)
    assert 'from "three"' in scene and "dispose" in scene and "forceContextLoss" in scene   # releases the GL context
    for rel in ("src/lib/analytics.js", "src/lib/apiClient.js", "src/components/AnalyticsControls.jsx", "src/main.tsx", "src/App.jsx"):
        assert "portfolioView.js" not in _read(rel), f"{rel} would pull the whole portfolio helper module into the entry chunk"
    # reduced motion switches everything off before anything is requested
    helper = _read("src/lib/portfolioView.js")
    assert "if (embedded || reducedMotion) return { gsap: false, scene: false }" in helper
    assert "prefers-reduced-motion" in view and "plan.gsap" in view


# --- no component is used without being imported or defined -----------------------------------------------------------
# An undefined component is a ReferenceError at render time, and neither the typecheck (the app is mostly .jsx) nor the build catches
# it: #89 removed a Preview component but left one <Preview /> behind, and the whole Portfolio page crashed in production.

_JSX_TAG = re.compile(r"<([A-Z][A-Za-z0-9_$]*)\b")
_WORD = re.compile(r"[A-Za-z_$][\w$]*")


def _declared_names(src: str) -> set[str]:
    names: set[str] = set()
    for m in re.finditer(r"import\s+([^;]+?)\s+from\s+[\"']", src):
        names.update(_WORD.findall(m.group(1)))
    for m in re.finditer(r"\b(?:function|class|const|let|var)\s+([A-Za-z_$][\w$]*)", src):
        names.add(m.group(1))
    for m in re.finditer(r"\{([^{}]*)\}\s*=[^=>]", src):                       # const { A, b: C } = ...
        names.update(_WORD.findall(m.group(1)))
    for m in re.finditer(r"\(\s*\{([^{}]*)\}[^)]*\)", src):                 # ({ A, icon: Icon }) => ...
        names.update(_WORD.findall(m.group(1)))
    for m in re.finditer(r"\(([^()]*)\)\s*(?:=>|\{)", src):                  # (Icon) => ... and function params
        names.update(_WORD.findall(m.group(1)))
    return names


def _undefined_components(src: str) -> set[str]:
    src = re.sub(r"/\*.*?\*/|//[^\n]*", "", src, flags=re.S)
    return {t for t in _JSX_TAG.findall(src) if t not in _declared_names(src)}


def test_the_checker_finds_an_undefined_component():
    assert _undefined_components("import A from 'a';\nexport default function P() { return <div><A /><Preview p={1} /></div>; }") == {"Preview"}
    ok = "import { Box } from 'b';\nconst Row = () => <Box />;\nexport default function P({ icon: Icon }) { return <Row><Icon /></Row>; }"
    assert _undefined_components(ok) == set()


def test_every_component_used_in_the_frontend_is_imported_or_defined():
    problems = {}
    for path in sorted(WEB.glob("src/**/*.jsx")) + sorted(WEB.glob("src/**/*.tsx")):
        missing = _undefined_components(path.read_text(encoding="utf-8"))
        if missing:
            problems[str(path.relative_to(WEB))] = sorted(missing)
    assert not problems, f"components used but never imported or defined (a ReferenceError at render time): {problems}"
