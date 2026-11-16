"""An idle worker must stay quiet on a command-metered Redis (Upstash free tier: 500,000 commands a month)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_worker_polls_the_broker_rarely_and_has_no_remote_control_channel():
    from src.tasks import app

    opts = app.conf.broker_transport_options
    assert opts["polling_interval"] >= 30          # one empty BRPOP per 30 s, not per second
    assert opts["health_check_interval"] >= 60
    assert app.conf.worker_enable_remote_control is False


def test_kombu_turns_polling_interval_into_the_brpop_timeout():
    """If a Kombu upgrade stops honouring the option, the idle traffic silently returns; this fails first."""
    from kombu import Connection

    conn = Connection("redis://localhost:6379/0", transport_options={"polling_interval": 30})
    assert conn.transport.brpop_timeout == 30
    assert Connection("redis://localhost:6379/0").transport.brpop_timeout == 1     # the default we are avoiding


def test_pm2_launches_the_worker_without_the_cluster_chatter():
    text = (ROOT / "infra" / "gcp" / "ecosystem.config.js").read_text(encoding="utf-8")
    args = re.search(r'args:\s*"(-A src\.tasks worker[^"]*)"', text).group(1)
    for flag in ("--without-gossip", "--without-mingle", "--without-heartbeat"):
        assert flag in args
