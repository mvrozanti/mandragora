import asyncio
import json

import main
import poller


def _watcher(wid):
    return next(w for w in asyncio.run(main.list_watchers()) if w["id"] == wid)


def test_counts_honour_the_match_rule(db, make_watcher, make_event):
    wid = make_watcher(ai_spec=None, match_rule="electrum")
    hit = make_event(wid, external_id="a", title="electrum wallet drained")
    make_event(wid, external_id="b", title="some other headline")
    w = _watcher(wid)
    assert (w["trigger_count"], w["open_trigger_count"], w["state"]) == (1, 1, "triggered")
    assert [t["id"] for t in asyncio.run(main.recent_triggers(limit=20, open_only=1, pushing=1))] == [hit]
    assert [t["id"] for t in asyncio.run(main.watcher_triggers(wid, limit=50))] == [hit]


def test_a_rule_that_rejects_everything_leaves_the_watch_waiting(db, make_watcher, make_event):
    wid = make_watcher(ai_spec=None, match_rule="electrum")
    make_event(wid, external_id="a", title="nothing relevant")
    w = _watcher(wid)
    assert (w["trigger_count"], w["open_trigger_count"], w["state"]) == (0, 0, "waiting")
    assert w["unacked_count"] == 1


def test_prereleases_are_not_triggers(db, make_watcher, make_event):
    wid = make_watcher(kind="github_release", target="spesmilo/electrum", ai_spec=None)
    make_event(wid, external_id="rc", raw=json.dumps({"prerelease": True}))
    final = make_event(wid, external_id="v1", raw=json.dumps({"prerelease": False}))
    assert _watcher(wid)["open_trigger_count"] == 1
    assert [t["id"] for t in asyncio.run(main.watcher_triggers(wid, limit=50))] == [final]


def test_patch_reports_the_same_counts_as_the_list(db, make_watcher, make_event):
    wid = make_watcher(ai_spec=None, match_rule="electrum")
    make_event(wid, external_id="a", title="electrum release")
    make_event(wid, external_id="b", title="unrelated")
    out = asyncio.run(main.patch_watcher(wid, {"name": "renamed"}))
    w = _watcher(wid)
    assert (out["trigger_count"], out["open_trigger_count"]) == (w["trigger_count"], w["open_trigger_count"]) == (1, 1)


def test_counts_agree_with_what_push_delivers(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None, match_rule="electrum OR wallet")
    for i, title in enumerate(["electrum 5", "new wallet", "kernel news", "weather"]):
        make_event(wid, external_id=f"e{i}", title=title)
    asyncio.run(poller._push_pending(db))
    listed = asyncio.run(main.recent_triggers(limit=20, open_only=1, pushing=1))
    assert sorted(t["id"] for t in listed) == sorted(captured_sends)
    assert _watcher(wid)["open_trigger_count"] == len(captured_sends) == 2


def test_an_unparseable_stored_rule_lets_events_through(db, make_watcher, make_event):
    wid = make_watcher(ai_spec=None, match_rule="a AND (")
    make_event(wid, external_id="a", title="anything")
    assert _watcher(wid)["open_trigger_count"] == 1
