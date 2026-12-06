"""Regression tests for synchronization gates in the supplier event loop."""

from unittest.mock import MagicMock, patch

import pytest

from supplier.bitcoin_rpc import RPCError
from supplier.health import HealthState
from supplier.main import _await_tor, _node_sync_status, run
from supplier.tor import PublishTargetUnavailableError


@pytest.mark.parametrize(
    "chain_info",
    [
        {"blocks": 970518, "initialblockdownload": False},
        {"blocks": 970518, "headers": None, "initialblockdownload": False},
        {"blocks": 970518, "headers": "970546", "initialblockdownload": False},
        {"blocks": True, "headers": 970546, "initialblockdownload": False},
        {"blocks": 970546, "headers": 970518, "initialblockdownload": False},
        {"blocks": 970546, "headers": 970546},
        {"blocks": 970546, "headers": 970546, "initialblockdownload": None},
        {"blocks": 970546, "headers": 970546, "initialblockdownload": 0},
        {"blocks": 970546, "headers": 970546, "initialblockdownload": 1},
        {"blocks": 970546, "headers": 970546, "initialblockdownload": "false"},
    ],
)
def test_node_sync_status_fails_closed_for_invalid_sync_evidence(chain_info):
    synchronized, _, message = _node_sync_status(chain_info)

    assert synchronized is False
    assert message


def test_node_sync_status_is_stateless_for_legitimate_reorgs():
    assert _node_sync_status({
        "blocks": 970534,
        "headers": 970534,
        "initialblockdownload": False,
    })[:2] == (True, 970534)
    assert _node_sync_status({
        "blocks": 970533,
        "headers": 970533,
        "initialblockdownload": False,
    })[:2] == (True, 970533)


def test_await_tor_records_target_outage_without_going_stale():
    config = MagicMock()
    config.pyblock_endpoint = ("example.onion", 80)
    health = HealthState()
    recorded_states = []

    def wait_until_ready(host, port, on_wait):
        assert (host, port) == ("example.onion", 80)
        on_wait(PublishTargetUnavailableError("onion service introduction failed"))

    def record_health(state):
        recorded_states.append((state.state, state.message, state.updated_at))

    with (
        patch("supplier.main.tor.wait_until_ready", side_effect=wait_until_ready),
        patch("supplier.main.write_health", side_effect=record_health),
    ):
        _await_tor(health, config)

    assert recorded_states
    assert recorded_states[-1][0] == "pyblock_unreachable"
    assert "introduction failed" in recorded_states[-1][1]


def test_loop_refuses_stale_template_then_resumes_when_headers_are_caught_up():
    class StopLoop(Exception):
        pass

    config = MagicMock()
    config.uses_tor = False
    config.supplier_name = None
    config.rpc_host = "bitcoind.embassy"
    config.rpc_port = 8332
    config.network = "clearnet"
    config.pyblock_url = "http://pool.pyblock.xyz:5800/"

    rpc = MagicMock()
    rpc.getnetworkinfo.return_value = {"subversion": "/Bitcoin Knots:29.4.1/"}
    rpc.getblockchaininfo.side_effect = [
        {
            "blocks": 970518,
            "headers": 970546,
            "initialblockdownload": False,
            "verificationprogress": 0.999,
        },
        {
            "blocks": 970546,
            "headers": 970546,
            "initialblockdownload": False,
            "verificationprogress": 1.0,
        },
    ]
    template = {"height": 970547, "rules": ["segwit", "blake2b"]}
    rpc.getblocktemplate.return_value = template

    publisher = MagicMock()
    health = HealthState()
    health.set("starting", "Supplier starting")
    recorded_states = []

    def record_health(state):
        recorded_states.append((state.state, state.message))

    def publish_after_sync(gbt):
        assert gbt == template
        assert rpc.getblockchaininfo.call_count == 2
        assert any(
            state == "node_unsynced" and "970518" in message and "970546" in message
            for state, message in recorded_states
        )
        return {"ok": True}

    publisher.publish.side_effect = publish_after_sync

    with (
        patch("supplier.main.write_state", return_value=health),
        patch("supplier.main.write_pid", return_value=1234),
        patch("supplier.main.signal.signal"),
        patch("supplier.main._load_config", return_value=config),
        patch("supplier.main.BitcoinRPC", return_value=rpc),
        patch("supplier.main.PyblockPublisher", return_value=publisher),
        patch("supplier.main.write_health", side_effect=record_health),
        patch("supplier.main.time.sleep", side_effect=[None, StopLoop]),
    ):
        with pytest.raises(StopLoop):
            run()

    publisher.publish.assert_called_once_with(template)
    assert health.state == "healthy_active"


KNOTS_UA = "/Satoshi:29.5.0/Knots:20260508/"


def _synced(height: int) -> dict:
    return {
        "blocks": height,
        "headers": height,
        "initialblockdownload": False,
        "verificationprogress": 1.0,
    }


def _run_loop(rpc, publisher, sleeps: int):
    """Run the event loop with mocked collaborators for ``sleeps`` sleep calls.

    Returns the health object and the list of recorded (state, message) pairs.
    """

    class StopLoop(Exception):
        pass

    config = MagicMock()
    config.uses_tor = False
    config.supplier_name = None
    config.rpc_host = "bitcoind.embassy"
    config.rpc_port = 8332
    config.network = "clearnet"
    config.pyblock_url = "http://pool.pyblock.xyz:5800/"

    health = HealthState()
    health.set("starting", "Supplier starting")
    recorded_states = []

    def record_health(state):
        recorded_states.append((state.state, state.message))

    with (
        patch("supplier.main.write_state", return_value=health),
        patch("supplier.main.write_pid", return_value=1234),
        patch("supplier.main.signal.signal"),
        patch("supplier.main._load_config", return_value=config),
        patch("supplier.main.BitcoinRPC", return_value=rpc),
        patch("supplier.main.PyblockPublisher", return_value=publisher),
        patch("supplier.main.write_health", side_effect=record_health),
        patch("supplier.main.time.sleep", side_effect=[None] * (sleeps - 1) + [StopLoop]),
    ):
        with pytest.raises(StopLoop):
            run()

    return health, recorded_states


def test_loop_retries_node_ua_and_never_publishes_without_it():
    """Issue #16: a node still loading at startup must not lead to a UA-less publish.

    PyBLOCK bans the payout address when the UA does not identify Bitcoin
    Knots, so the supplier must keep retrying the UA and hold back every
    template until it has one.
    """
    rpc = MagicMock()
    rpc.getnetworkinfo.side_effect = [
        RPCError("[Errno 104] Connection reset by peer"),
        {"subversion": ""},
        {"subversion": 12345},
        {"subversion": KNOTS_UA},
    ]
    rpc.getblockchaininfo.return_value = _synced(981445)
    rpc.getblocktemplate.return_value = {"height": 981446}

    publisher = MagicMock()
    publisher.node_ua = ""
    ua_at_publish = []

    def publish(gbt):
        ua_at_publish.append(publisher.node_ua)
        return {"ok": True}

    publisher.publish.side_effect = publish

    health, recorded = _run_loop(rpc, publisher, sleeps=4)

    assert rpc.getnetworkinfo.call_count == 4
    assert ua_at_publish == [KNOTS_UA]
    waiting = [m for s, m in recorded if s == "node_unavailable" and "user agent" in m]
    # One record per failed attempt; the pre-publish heartbeat then repeats the
    # last state once more before the publish result replaces it.
    assert len(waiting) == 4
    assert "Connection reset" in waiting[0]
    assert all("reported none" in m for m in waiting[1:])
    assert health.state == "healthy_active"


def test_loop_reads_node_ua_again_after_a_node_outage():
    """A node that restarts may come back as a different version; re-read its UA."""
    new_ua = "/Satoshi:29.6.0/Knots:20261101/"
    rpc = MagicMock()
    rpc.getnetworkinfo.side_effect = [{"subversion": KNOTS_UA}, {"subversion": new_ua}]
    rpc.getblockchaininfo.side_effect = [
        _synced(981445),
        RPCError("Loading block index…"),
        _synced(981446),
    ]
    rpc.getblocktemplate.return_value = {"height": 981447}

    publisher = MagicMock()
    publisher.node_ua = ""
    ua_at_publish = []

    def publish(gbt):
        ua_at_publish.append(publisher.node_ua)
        return {"ok": True}

    publisher.publish.side_effect = publish

    _run_loop(rpc, publisher, sleeps=3)

    assert ua_at_publish == [KNOTS_UA, new_ua]


def test_loop_warns_when_node_ua_is_not_knots(caplog):
    rpc = MagicMock()
    rpc.getnetworkinfo.return_value = {"subversion": "/Satoshi:29.0.0/"}
    rpc.getblockchaininfo.return_value = _synced(981445)
    rpc.getblocktemplate.return_value = {"height": 981446}
    publisher = MagicMock()
    publisher.node_ua = ""
    publisher.publish.return_value = {"ok": True}

    with caplog.at_level("WARNING", logger="pyblock-supplier"):
        _run_loop(rpc, publisher, sleeps=1)

    assert any("Knots" in r.getMessage() for r in caplog.records)
