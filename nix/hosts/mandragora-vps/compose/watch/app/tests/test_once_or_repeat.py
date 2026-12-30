import asyncio
import json

import pytest

import compose
import inbox
import llm
import main
import poller
import sources
from fastapi import HTTPException


def _watchers():
    return {w["id"]: w for w in asyncio.run(main.list_watchers())}


def _open():
    return [t["id"] for t in asyncio.run(main.recent_triggers(limit=50, open_only=1, pushing=1))]


def _patch(wid, **body):
    return asyncio.run(main.patch_watcher(wid, body))


def _push(db):
    return asyncio.run(poller._push_pending(db))


@pytest.fixture
def say(db, monkeypatch):
    prompts = []

    def _say(text, plans, good=lambda entry: True, **body):
        answers = list(plans)

        async def complete(system, prompt):
            prompts.append(prompt)
            return json.dumps(answers.pop(0)), "stub"

        async def probe(entry):
            ok = good(entry)
            return {**entry, "ok": ok, "error": None if ok else f"no {entry['target']}",
                    "resolved_target": entry["target"], "samples": [], "available": 0}

        monkeypatch.setattr(compose.llm, "complete", complete)
        monkeypatch.setattr(compose, "probe_source", probe)
        return asyncio.run(main.quick_watch({"text": text, **body}))

    _say.prompts = prompts
    return _say


def _plan(*targets, stop_after=1, match=""):
    return {"name": "n", "stop_after": stop_after,
            "sources": [{"kind": "hn_search", "target": t, "match": match, "why": ""} for t in targets]}


def test_a_sentence_becomes_one_watch_with_every_place(say):
    out = say("a kindle jailbreak is released", [_plan("a", "b")], stop_after=0)
    assert out["ok"] and len(out["created"]) == 2
    places = _watchers().values()
    assert {p["watch_id"] for p in places} == {out["watch_id"]}
    assert {p["condition"] for p in places} == {"a kindle jailbreak is released"}


@pytest.mark.parametrize("chosen", [0, 1])
def test_the_choice_beats_what_the_model_guessed(say, chosen):
    out = say("x", [_plan("a", stop_after=1 - chosen)], stop_after=chosen)
    assert out["stop_after"] == chosen
    assert [w["stop_after"] for w in _watchers().values()] == [chosen]


def test_without_a_choice_the_guess_stands(say):
    assert say("x", [_plan("a", stop_after=1)])["stop_after"] == 1


@pytest.mark.parametrize("bad", ["once", -1, 1.5])
def test_a_choice_that_makes_no_sense_is_refused(say, bad):
    with pytest.raises(HTTPException) as caught:
        say("x", [_plan("a")], stop_after=bad)
    assert caught.value.status_code == 400


def test_a_source_that_does_not_exist_gets_one_more_try(say):
    out = say("electrum ships", [_plan("electrum/electrum"), _plan("spesmilo/electrum")],
              good=lambda e: e["target"] != "electrum/electrum", stop_after=0)
    assert [c["target"] for c in out["created"]] == ["spesmilo/electrum"]
    assert "no electrum/electrum" in say.prompts[1]


def test_two_bad_tries_create_nothing(say, db):
    with pytest.raises(HTTPException) as caught:
        say("x", [_plan("a"), _plan("b")], good=lambda e: False, stop_after=1)
    assert caught.value.status_code == 400
    assert _watchers() == {}


def test_a_rule_that_does_not_parse_is_a_bad_try(say):
    out = say("x", [_plan("a", match="(open"), _plan("a", match="fine")], stop_after=0)
    assert [c["match_rule"] for c in out["created"]] == ["fine"]


def test_asking_twice_names_the_watch_and_leaves_no_empty_one(say, db):
    say("first", [_plan("a")], stop_after=1)
    with pytest.raises(HTTPException) as caught:
        say("second", [_plan("a")], stop_after=1)
    assert caught.value.status_code == 409 and "'first'" in caught.value.detail
    c = db()
    assert c.execute("SELECT COUNT(*) FROM watches").fetchone()[0] == 1
    c.close()


def test_once_sends_one_message_even_when_three_match_at_once(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None)
    _patch(wid, stop_after=1)
    first, second, third = (make_event(wid, external_id=e) for e in "abc")
    _push(db)
    _push(db)
    assert captured_sends == [first]
    assert _open() == [third, second, first]


def test_once_stops_every_place_in_the_same_pass(say, db, make_event, captured_sends):
    out = say("x", [_plan("a", "b")], stop_after=1)
    a, b = (c["id"] for c in out["created"])
    first = make_event(a, external_id="1")
    make_event(b, external_id="2")
    _push(db)
    assert captured_sends == [first]
    assert all(w["finished"] and not w["enabled"] for w in _watchers().values())


def test_what_a_finished_watch_caught_still_needs_you(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None)
    _patch(wid, stop_after=1)
    eid = make_event(wid)
    _push(db)
    assert _open() == [eid]
    assert _watchers()[wid]["state"] == "triggered"
    asyncio.run(main.ack_event(eid))
    assert _open() == []
    assert _watchers()[wid]["state"] == "done"


def test_a_repeating_watch_goes_back_to_waiting(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None)
    one = make_event(wid, external_id="1")
    _push(db)
    asyncio.run(main.ack_event(one))
    assert _watchers()[wid]["state"] == "waiting"
    two = make_event(wid, external_id="2")
    _push(db)
    assert captured_sends == [one, two]
    assert _watchers()[wid]["enabled"]


def test_an_old_repeating_watch_set_to_once_waits_for_the_next_one(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None)
    make_event(wid, external_id="1")
    _push(db)
    _patch(wid, stop_after=1)
    _push(db)
    assert _watchers()[wid]["enabled"]
    make_event(wid, external_id="2")
    _push(db)
    assert _watchers()[wid]["finished"]


def test_a_reminder_does_not_use_up_once(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None, requires_ack=1, reminder_interval=60)
    make_event(wid, last_reminder_at="2020-01-01T00:00:00Z")
    _patch(wid, stop_after=1)
    _push(db)
    assert len(captured_sends) == 1
    assert _watchers()[wid]["enabled"]


def test_a_finished_nagging_watch_keeps_nagging_about_what_it_sent(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None, requires_ack=1, reminder_interval=60)
    _patch(wid, stop_after=1)
    sent = make_event(wid, external_id="1")
    make_event(wid, external_id="2")
    _push(db)
    c = db()
    c.execute("UPDATE events SET last_reminder_at = '2020-01-01T00:00:00Z'")
    c.close()
    _push(db)
    assert captured_sends == [sent, sent]


def test_watch_again_fires_on_the_next_thing_only(db, make_watcher, make_event, captured_sends):
    wid = make_watcher(ai_spec=None)
    _patch(wid, stop_after=1)
    first = make_event(wid, external_id="1")
    make_event(wid, external_id="2")
    _push(db)
    asyncio.run(main.toggle_watcher(wid))
    _push(db)
    assert captured_sends == [first]
    assert _watchers()[wid]["enabled"] and not _watchers()[wid]["finished"]
    third = make_event(wid, external_id="3")
    _push(db)
    assert captured_sends == [first, third]
    assert _watchers()[wid]["finished"]


def test_repeat_wakes_a_finished_watch_but_not_a_paused_one(db, make_watcher, make_event, captured_sends):
    done = make_watcher(target="done", ai_spec=None)
    _patch(done, stop_after=1)
    make_event(done)
    _push(db)
    paused = make_watcher(target="paused", ai_spec=None, enabled=0)
    assert _patch(done, stop_after=0)["enabled"] is True
    assert _patch(paused, stop_after=0)["enabled"] is False


def test_the_choice_covers_every_place_of_the_watch(say):
    out = say("x", [_plan("a", "b")], stop_after=0)
    _patch(out["created"][0]["id"], stop_after=1)
    assert [w["stop_after"] for w in _watchers().values()] == [1, 1]


def test_what_was_there_before_the_watch_is_not_a_trigger(db, make_watcher, captured_sends, monkeypatch):
    wid = make_watcher(ai_spec=None)
    feed = make_watcher(target="feed", ai_spec=None, push=0)

    async def fetch(kind, target, cursor):
        return [{"external_id": "old", "title": "old news"}], "cursor"

    monkeypatch.setattr(sources, "fetch", fetch)
    asyncio.run(poller.poll_once(db))
    assert captured_sends == [] and _open() == []
    assert _watchers()[wid]["state"] == "waiting" and _watchers()[wid]["trigger_count"] == 0
    assert _watchers()[feed]["trigger_count"] == 1


def test_only_the_last_message_says_it_has_stopped():
    assert "has stopped" in inbox.body({"title": "t", "is_last": True})
    assert "stopped" not in inbox.body({"title": "t", "is_last": False})


def _desktop(monkeypatch, answer):
    seen = []

    class Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def post(self, url, json):
            seen.append((url, json))
            if isinstance(answer, Exception):
                raise answer
            return answer

    monkeypatch.setattr(llm, "DESKTOP_URL", "http://desk/api/complete")
    monkeypatch.setattr(llm.httpx, "AsyncClient", Client)
    return seen


def test_the_desktop_model_is_used_without_any_key(monkeypatch):
    seen = _desktop(monkeypatch, llm.httpx.Response(200, json={"text": '{"ok": 1}'}))
    assert asyncio.run(llm.complete("s", "p")) == ('{"ok": 1}', "desktop")
    assert seen == [("http://desk/api/complete", {"system": "s", "prompt": "p"})]


@pytest.mark.parametrize("answer,said", [
    (llm.httpx.Response(409, json={"error": "GPU is busy with a game"}), "GPU is busy with a game"),
    (llm.httpx.Response(502, text="<html>"), "http 502"),
    (llm.httpx.ConnectError("refused"), "the desktop is off"),
    (llm.httpx.ReadTimeout("slow"), "took too long"),
])
def test_a_desktop_that_cannot_answer_says_why(monkeypatch, answer, said):
    _desktop(monkeypatch, answer)
    with pytest.raises(llm.NoProviderAvailable, match=said):
        asyncio.run(llm.complete("s", "p"))
