import asyncio
from email.utils import formatdate

import httpx
import pytest

import nuclear
import poller

NOW = 1_800_000_000.0

STRIKES = [
    "Nuclear strike hits Kyiv, Ukrainian officials say",
    "Russia launches nuclear missile at Ukraine",
    "Nuclear weapon detonated in Tel Aviv",
    "Nuclear explosion reported in Seoul",
    "BREAKING: Nuclear detonation confirmed near Warsaw",
    "Moscow hit by nuclear strike as war escalates",
    "Pakistan fires nuclear missiles at India",
    "Russia uses tactical nuclear weapon in Ukraine",
    "Nuclear missiles inbound to United States, Pentagon says",
    "Mushroom cloud seen over Tehran after huge blast",
    "Israel nuked: what we know so far",
    "Hundreds of thousands feared dead after nuclear attack on Mumbai",
    "‘Nuclear strike’ on Polish air base, Nato says",
    "BALLISTIC MISSILE THREAT INBOUND TO HAWAII. SEEK IMMEDIATE SHELTER. THIS IS NOT A DRILL",
    "Ataque nuclear atinge Kiev, diz governo ucraniano",
    "Rússia lança bomba nuclear contra a Ucrânia",
    "Explosão nuclear no Irã deixa milhares de mortos",
    "Cidade paquistanesa é atingida por míssil nuclear",
]

NOT_STRIKES = [
    "Putin threatens nuclear strike on Ukraine",
    "Could Russia launch a nuclear attack on Europe?",
    "North Korea fires nuclear-capable missile into sea",
    "North Korea conducts nuclear test",
    "80 years after the US dropped an atomic bomb on Hiroshima",
    "US strikes Iran nuclear sites",
    "Drone hits Zaporizhzhia nuclear power plant",
    "What would happen if a nuclear bomb hit New York",
    "No evidence Russia used nuclear weapon, IAEA says",
    "Netflix film imagines nuclear missile launched at Chicago",
    "Russia rehearses nuclear strike in Black Sea exercise",
    "North Korea launches new 'tactical nuclear attack submarine'",
    "North Korea says it has launched a nuclear attack submarine",
    "China is building launch pads near its nuclear missile silos",
    "Tucker Carlson claims Trump within days of launching nuclear strike on Iran",
    "France fires its newest nuclear missile from a submarine",
    "It's like a nuclear bomb has hit: shocked residents return home",
    "Trump descarta ataques nucleares contra o Irã",
    "Putin ameaça lançar ataque nuclear contra a Ucrânia",
    "O que aconteceria se uma bomba nuclear atingisse São Paulo",
    "Kim Jong-un diz que status nuclear da Coreia do Norte é inviolável",
]


@pytest.mark.parametrize("title", STRIKES)
def test_a_reported_strike_counts(title):
    assert nuclear.reports_strike(title)


@pytest.mark.parametrize("title", NOT_STRIKES)
def test_talk_about_one_does_not(title):
    assert not nuclear.reports_strike(title)


def rss(*items):
    body = "".join(
        f"<item><title>{title}</title><link>https://x.invalid/{i}</link>"
        + (f"<pubDate>{formatdate(when)}</pubDate>" if when else "")
        + (f'<source url="{source}">Name</source>' if source else "")
        + "</item>"
        for i, (title, when, source) in enumerate(items)
    )
    return f'<?xml version="1.0"?><rss><channel>{body}</channel></rss>'.encode()


def sighting(outlet, title, at):
    return {"outlet": outlet, "title": title, "key": title.lower(), "link": "https://x.invalid", "at": at}


def test_one_outlet_is_not_enough():
    rows = [sighting("bbc", "Nuclear strike hits Kyiv", NOW), sighting("bbc", "Nuclear blast in Kyiv", NOW + 5)]
    assert nuclear.corroborated(rows) == []


def test_two_outlets_inside_the_window_agree():
    rows = [sighting("bbc", "Nuclear strike hits Kyiv", NOW), sighting("dw", "Nuclear blast in Kyiv", NOW + 14 * 60)]
    assert [r["outlet"] for r in nuclear.corroborated(rows)] == ["bbc", "dw"]
    rows[1]["at"] = NOW + 16 * 60
    assert nuclear.corroborated(rows) == []


def test_the_same_agency_headline_on_two_sites_is_one_report():
    rows = [sighting("cbs", "Nuclear strike hits Kyiv", NOW), sighting("abc", "Nuclear strike hits Kyiv", NOW + 5)]
    assert nuclear.corroborated(rows) == []


def test_a_restart_only_believes_headlines_that_are_dated_recent():
    feed = nuclear.Feed("x", "x", "https://x.invalid")
    items = nuclear.parse_items(rss(
        ("Nuclear strike hits Kyiv", NOW - 7200, None),
        ("Nuclear blast levels Odesa", NOW - 60, None),
        ("Nuclear attack on Lviv", None, None),
    ))
    assert [f["title"] for f in feed.absorb(items, NOW)] == ["Nuclear blast levels Odesa"]


def test_a_live_page_that_changes_its_headline_counts_from_the_change():
    feed = nuclear.Feed("x", "x", "https://x.invalid")
    opened = NOW - 5 * 3600
    feed.absorb(nuclear.parse_items(rss(("War live: talks resume", opened, None))), NOW)
    found = feed.absorb(nuclear.parse_items(rss(("War live: nuclear strike hits Kyiv", opened, None))), NOW + 60)
    assert [f["at"] for f in found] == [NOW + 60]
    assert feed.absorb(nuclear.parse_items(rss(("War live: nuclear strike hits Kyiv", opened, None))), NOW + 120) == []


def test_an_old_story_that_comes_back_is_ignored():
    feed = nuclear.Feed("x", "x", "https://x.invalid")
    feed.absorb([], NOW)
    assert feed.absorb(nuclear.parse_items(rss(("Nuclear strike hits Kyiv", NOW - 3 * 86400, None))), NOW + 60) == []


def test_google_news_counts_only_known_publishers():
    feed = nuclear.Feed("gnews", None, "https://x.invalid")
    feed.absorb([], NOW)
    items = nuclear.parse_items(rss(
        ("Nuclear strike hits Kyiv - Name", NOW, "https://www.reuters.com"),
        ("Nuclear blast in Kyiv - Name", NOW, "https://clickfarm.invalid"),
    ))
    found = feed.absorb(items, NOW + 60)
    assert [(f["outlet"], f["title"]) for f in found] == [("reuters", "Nuclear strike hits Kyiv")]


def warning(**changes):
    props = {"id": "a1", "event": "Civil Danger Warning", "status": "Actual", "messageType": "Alert", "areaDesc": "Hawaii",
             "description": "Ballistic missile threat inbound to Hawaii. Seek immediate shelter."}
    return {"properties": {**props, **changes}}


def test_an_official_missile_warning_is_enough_alone():
    assert "Hawaii" in nuclear.official_alarm(warning())["title"]


@pytest.mark.parametrize("changes", [
    {"status": "Test"},
    {"status": "Exercise"},
    {"messageType": "Cancel"},
    {"description": "Water main break. Boil water before use."},
    {"description": "There is no missile threat to Hawaii. The ballistic missile alert was a false alarm."},
])
def test_other_official_messages_are_not(changes):
    assert nuclear.official_alarm(warning(**changes)) is None


@pytest.fixture
def alarm_db(db):
    import main

    nuclear.bootstrap(db, main.create_watch)
    return db


def news(at=NOW, outlet="bbc"):
    return nuclear.news_alarm([sighting(outlet, "Nuclear strike hits Kyiv", at), sighting("dw", "Nuclear blast in Kyiv", at)])


def test_an_alarm_stays_active_until_accepted(alarm_db):
    import main

    at = nuclear.now()
    assert nuclear.raise_alarm(alarm_db, news(at), at) == 1
    state = nuclear.state(alarm_db)
    assert state["title"] == "NUCLEAR ALARM: Nuclear strike hits Kyiv" and state["test"] is False
    asyncio.run(main.ack_event(state["event"]))
    assert nuclear.state(alarm_db) is None


def test_headlines_stay_quiet_after_accepting_but_an_official_warning_does_not(alarm_db):
    import main

    at = nuclear.now()
    nuclear.raise_alarm(alarm_db, news(at), at)
    assert nuclear.raise_alarm(alarm_db, news(at + 1, "nyt"), at + 1) == 0
    asyncio.run(main.ack_event(nuclear.state(alarm_db)["event"]))
    assert nuclear.raise_alarm(alarm_db, news(at + 7200, "nyt"), at + 7200) == 0
    assert nuclear.raise_alarm(alarm_db, nuclear.official_alarm(warning()), at + 7200) == 1


def test_a_test_does_not_start_the_quiet_period_or_hide_a_real_alarm(alarm_db):
    at = nuclear.now()
    assert nuclear.raise_test(alarm_db)["test"] is True
    assert nuclear.raise_alarm(alarm_db, news(at), at) == 1
    nuclear.raise_test(alarm_db)
    assert nuclear.state(alarm_db)["test"] is False


def test_a_forgotten_test_ends_by_itself_and_a_real_alarm_does_not(alarm_db, monkeypatch):
    at = nuclear.now()
    nuclear.raise_test(alarm_db)
    monkeypatch.setattr(nuclear, "now", lambda: at + nuclear.TEST_SECONDS + 5)
    assert nuclear.state(alarm_db) is None
    monkeypatch.setattr(nuclear, "now", lambda: at)
    nuclear.raise_alarm(alarm_db, news(at), at)
    monkeypatch.setattr(nuclear, "now", lambda: at + 86400)
    assert nuclear.state(alarm_db) is not None


def test_pausing_the_watch_silences_it(alarm_db):
    import main

    c = alarm_db()
    wid = nuclear.watcher(c)["id"]
    c.close()
    asyncio.run(main.toggle_watcher(wid))
    assert nuclear.raise_alarm(alarm_db, news(), NOW) == 0
    nuclear.raise_test(alarm_db)
    assert nuclear.state(alarm_db) is None


def test_deleting_the_watch_survives_a_restart(alarm_db):
    import main

    c = alarm_db()
    asyncio.run(main.delete_watch(nuclear.watcher(c)["watch_id"]))
    nuclear.bootstrap(alarm_db, main.create_watch)
    assert nuclear.watcher(c) is None
    c.close()


def test_delivery_repeats_until_the_desktop_takes_it(alarm_db, monkeypatch):
    answers = [False, True]
    sent = []

    async def push(watcher, event):
        sent.append((watcher["kind"], event["title"]))
        return answers.pop(0)

    monkeypatch.setattr(nuclear.inbox, "INBOX_URL", "http://desk.invalid")
    monkeypatch.setattr(nuclear.inbox, "push_event", push)
    assert asyncio.run(nuclear.deliver(alarm_db)) is None
    nuclear.raise_test(alarm_db)
    assert [asyncio.run(nuclear.deliver(alarm_db)) for _ in range(3)] == [False, True, None]
    assert len(sent) == 2


def test_the_push_rings_the_siren_on_the_phone(alarm_db):
    payload = nuclear.inbox.event_payload({"id": 1, "kind": nuclear.KIND, "target": "*", "requires_ack": 1}, {"id": 9, "title": "t"})
    assert payload["level"] == "siren" and payload["ref"]["event"] == 9


def test_the_slow_poller_leaves_it_alone(alarm_db, captured_sends):
    nuclear.raise_test(alarm_db)
    result = asyncio.run(poller.poll_once(alarm_db))
    assert result["watchers"] == 0 and captured_sends == []


def test_waiting_returns_as_soon_as_the_alarm_is_accepted(alarm_db, monkeypatch):
    import main

    monkeypatch.setattr(nuclear, "WAIT_STEP", 0.01)
    event = nuclear.raise_test(alarm_db)["event"]

    async def scenario():
        waiting = asyncio.create_task(nuclear.wait_state(alarm_db, event, 20))
        await asyncio.sleep(0.05)
        assert not waiting.done()
        await main.ack_event(event)
        return await asyncio.wait_for(waiting, 2)

    assert asyncio.run(scenario()) == {"event": 0, "alarm": None}


def monitor_with(conn, monkeypatch, bodies, official=()):
    def answer(request):
        if "weather.gov" in request.url.host:
            return httpx.Response(200, json={"features": list(official)})
        body = bodies.get(request.url.host)
        return httpx.Response(200, content=body) if body else httpx.Response(503)

    real = httpx.AsyncClient
    monkeypatch.setattr(nuclear.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer), **kw))
    return nuclear.Monitor(conn)


def test_two_feeds_raise_one_alarm_end_to_end(alarm_db, monkeypatch):
    at = nuclear.now()
    monitor = monitor_with(alarm_db, monkeypatch, {
        "feeds.bbci.co.uk": rss(("Nuclear strike hits Kyiv", at - 60, None)),
        "rss.dw.com": rss(("Nuclear explosion reported in Kyiv", at - 30, None)),
        "feeds.npr.org": rss(("Local bakery wins prize", at, None)),
    })
    assert asyncio.run(monitor.look())["raised"] == 1
    assert "dw: Nuclear explosion reported in Kyiv" in nuclear.state(alarm_db)["text"]
    assert asyncio.run(monitor.look())["raised"] == 0


def test_an_official_warning_raises_one_alarm_end_to_end(alarm_db, monkeypatch):
    monitor = monitor_with(alarm_db, monkeypatch, {}, official=[warning()])
    assert asyncio.run(monitor.look())["raised"] == 1


def test_a_failing_feed_backs_off_and_too_few_outlets_shows_as_failing(alarm_db, monkeypatch):
    told = []

    async def broadcast(text, **kw):
        told.append(kw["title"])
        return True

    monitor = monitor_with(alarm_db, monkeypatch, {})
    monkeypatch.setattr(nuclear.inbox, "broadcast", broadcast)
    assert asyncio.run(monitor.look())["answering"] == 0
    assert all(f.wait_until > nuclear.now() for f in monitor.feeds)
    c = alarm_db()
    assert nuclear.watcher(c)["last_error"] == "only 0 news outlets answer"
    c.close()
    later = nuclear.now() + nuclear.BLIND_AFTER + 60
    monkeypatch.setattr(nuclear, "now", lambda: later)
    asyncio.run(monitor.look())
    asyncio.run(monitor.look())
    assert told == ["nuclear alarm is blind"]
