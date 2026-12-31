import asyncio
import json
import logging
import os
import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

import httpx

import inbox
import poller
import sources
import stats

log = logging.getLogger("watch.nuclear")

KIND = poller.OWN_LOOP_KIND
CONDITION = "a nuclear attack is reported"
INTERVAL = float(os.environ.get("WATCH_NUCLEAR_INTERVAL", "60"))
WINDOW = 15 * 60
FRESH = 60 * 60
RESURFACED = 24 * 3600
# Coverage goes on for days after an attack; headlines must not ring again each time one is accepted.
NEWS_COOLDOWN = 6 * 3600
OFFICIAL_COOLDOWN = 3600
TEST_SECONDS = 120
BACKOFF_CAP = 1800
MIN_ANSWERING = 5
BLIND_AFTER = 30 * 60
BLIND_REPEAT = 24 * 3600
WAIT_MAX = 50
WAIT_STEP = 1.0

FEEDS = {
    "bbc": ("bbc", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    "bbc-top": ("bbc", "https://feeds.bbci.co.uk/news/rss.xml"),
    "aljazeera": ("aljazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    "guardian": ("guardian", "https://www.theguardian.com/world/rss"),
    "nyt": ("nyt", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
    "nyt-home": ("nyt", "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml"),
    "g1": ("globo", "https://g1.globo.com/rss/g1/mundo/"),
    "folha": ("folha", "https://feeds.folha.uol.com.br/mundo/rss091.xml"),
    "dw": ("dw", "https://rss.dw.com/rdf/rss-en-world"),
    "france24": ("france24", "https://www.france24.com/en/rss"),
    "npr": ("npr", "https://feeds.npr.org/1001/rss.xml"),
    "sky": ("sky", "https://feeds.skynews.com/feeds/rss/world.xml"),
    "cbs": ("cbs", "https://www.cbsnews.com/latest/rss/world"),
    "abc": ("abc", "https://abcnews.go.com/abcnews/internationalheadlines"),
    "cnbc": ("cnbc", "https://www.cnbc.com/id/100727362/device/rss/rss.html"),
    "yonhap": ("yonhap", "https://en.yna.co.kr/RSS/news.xml"),
    "gnews": (None, "https://news.google.com/rss/search?q=nuclear+when:1h&hl=en-US&gl=US&ceid=US:en"),
}

# Google News also lists content farms, so only these publishers count, under the same names as FEEDS.
PUBLISHERS = {
    "reuters.com": "reuters", "apnews.com": "ap", "afp.com": "afp", "bloomberg.com": "bloomberg",
    "washingtonpost.com": "washingtonpost", "wsj.com": "wsj", "ft.com": "ft", "cnn.com": "cnn",
    "nbcnews.com": "nbc", "politico.com": "politico", "economist.com": "economist",
    "bbc.com": "bbc", "bbc.co.uk": "bbc", "aljazeera.com": "aljazeera", "theguardian.com": "guardian",
    "nytimes.com": "nyt", "dw.com": "dw", "france24.com": "france24", "npr.org": "npr",
    "sky.com": "sky", "cbsnews.com": "cbs", "go.com": "abc", "cnbc.com": "cnbc",
    "yna.co.kr": "yonhap", "nhk.or.jp": "nhk", "kyodonews.net": "kyodo", "globo.com": "globo",
    "uol.com.br": "folha", "estadao.com.br": "estadao", "cnnbrasil.com.br": "cnn",
}

NWS_URL = (
    "https://api.weather.gov/alerts/active?event="
    "Civil%20Danger%20Warning,Civil%20Emergency%20Message"
)

ARM = r"(?:nuclear|atomic|thermonuclear|hydrogen)"
ARMS = r"(?:weapon|bomb|missile|warhead|device|icbm)s?"
BLOW = r"(?:attack|strike|explosion|detonation|blast)s?"
# Only these words may sit between "fires" and "nuclear": "launch pads near its nuclear silos" is not a launch.
COUNT = r"(?:(?:a|an|the|its|two|three|four|five|six|\d+|several|multiple|dozens of|more|another|first|second|tactical|strategic|low-yield|small|massive|devastating|russian|american|us|chinese|israeli|iranian|pakistani|indian|north korean) ){0,3}?"
ARM_PT = r"(?:nuclear|nucleares|at[ôo]mic[ao]s?)"
ARMS_PT = r"(?:bombas?|armas?|m[íi]ssil|m[íi]sseis|ogivas?)"

STRIKE_RE = re.compile(
    "|".join((
        rf"\b{ARM} {BLOW} (?:on|in|at|near|over|against|hits?|kills?|rocks?|levels?|destroys?|devastates?|reported|confirmed|under ?way)\b",
        rf"\b{ARM} {ARMS} (?:(?:has|have|had|is|are|was|were|been|being|just) )*(?:detonated?s?|explodes?|exploded|dropped|launched|fired|used|hits?|strikes?|struck|lands?|landed|inbound|incoming|heading)\b",
        rf"\b(?:launch(?:es|ed)?|fire[sd]?|drop(?:s|ped)?|detonate[sd]?|use[sd]|unleash(?:es|ed)?|explode[sd]?) {COUNT}{ARM} (?:{ARMS}|{BLOW})\b",
        rf"\b(?:hit|struck|attacked|destroyed|devastated|levell?ed) (?:by|with|in) {COUNT}{ARM} (?:{ARMS}|{BLOW})\b",
        rf"\bunder {ARM} attack\b",
        rf"\bnukes? (?:hits?|strikes?|struck|dropped|detonated|explodes?|launched)\b|\bnuked\b",
        r"\bmushroom cloud (?:seen|rises|over|above)\b",
        r"\bballistic missile threat inbound\b",
        rf"\bataques? {ARM_PT} (?:a|ao|aos|à|às|em|no|na|nos|nas|contra|atinge|mata|destr[óo]i|deixa|é confirmado)\b",
        rf"\b(?:explos[ãa]o|detona[çc][ãa]o) {ARM_PT} (?:em|no|na|nos|nas|atinge|mata|destr[óo]i|deixa|é confirmada)\b",
        rf"\b{ARMS_PT} {ARM_PT} (?:(?:é|são|foi|foram) )?(?:lan[çc]ad[ao]s?|detonad[ao]s?|usad[ao]s?|disparad[ao]s?|explodem?|explodiu|atinge|atingiu|atingem|cai|caiu)\b",
        rf"\b(?:lan[çc]a|lan[çc]ou|dispara|disparou|detona|detonou|usa|usou|joga|jogou) (?:[\wÀ-ú]+ ){{0,3}}?(?:{ARMS_PT}|ataque) {ARM_PT}\b",
        rf"\batingid[ao]s? por (?:[\wÀ-ú]+ ){{0,2}}?(?:{ARMS_PT}|ataque) {ARM_PT}\b",
    )),
    re.IGNORECASE,
)

# A headline that talks about an attack rather than reporting one: threats, plans, tests, history,
# fiction, denials, and "nuclear" as in power plants, submarines or test sites.
TALK_RE = re.compile(
    "|".join((
        r"\?",
        r"\b(?:1[89]\d\d|20[01]\d)s?\b",
        r"\b(?:hiroshima|nagasaki|chernobyl|chern[óo]bil|fukushima|oppenheimer|cold war|guerra fria|world war (?:ii|2|two)|wwii|segunda guerra|manhattan project|bikini|trinity|semipalatinsk)\b",
        r"\b(?:years?|decades?|century) (?:ago|after|since|later|on)\b|\banos (?:atr[áa]s|depois|ap[óo]s)\b|\bh[áa] \d+ anos\b|\b\d+(?:st|nd|rd|th)\b|\banniversary\b|\banivers[áa]rio\b|\bremember\w*|\bcommemorat\w*|\bsurvivors?\b|\bsobreviventes?\b|\bhibakusha\b|\bhistor(?:y|ic|ical|ian)\b|\bhist[óo]ri\w*",
        r"\b(?:tests?|tested|testing|testes?|testa|testou|(?<!not a )drills?|exercises?|exerc[íi]cios?|simulat\w*|simula\w*|rehears\w*|treina\w*|war ?games?|mock|dummy)\b",
        r"\b(?:could|would|may|might|can|cannot|can't|should|shall|if|unless|whether|will|won't|wouldn't|going to|to (?:use|launch|drop|fire|detonate|carry))\b",
        r"\b(?:poderia\w*|pode|podem|se|caso|deve|devem|vai|vão|iria|seria|para)\b",
        r"\b(?:threat(?!\s+inbound)\w*|warn\w*|fears?|feared(?! dead)|fearing|risks?|vow\w*|ready|readiness|prepar\w*|plans?|planned|planning|consider\w*|mull\w*|urg\w*|rul(?:e|es|ed|ing) out|possib\w*|potential\w*|hypothetical\w*|scenarios?|imagin\w*|deter\w*|prevent\w*|avoid\w*|stop\w*|ban|bans|banned|treaty|doctrine|policy|first[- ]use|chance|odds|likelihood|dangers?|brink|spectre|specter|talks?|debate\w*|authori[sz]\w*|permission|right to|calls? for|wants?|suggest\w*|propos\w*|hint\w*|joke\w*|against using|against the use)\b",
        r"\b(?:amea[çc]\w*|alert[ao]\w*|medo|temor\w*|teme\w*|risco\w*|prepara\w*|plan[oe]\w*|considera\w*|poss[íi]ve\w*|hip[óo]te\w*|cen[áa]rio\w*|imagin\w*|evita\w*|impedi\w*|pro[íi]b\w*|tratado|doutrina|defende\w*|sugere\w*|chance|perigo\w*|quer|querem)\b",
        r"\b(?:den(?:y|ies|ied|ial)|never|not(?! a drill)|no (?:\w+ ){0,2}(?:nuclear|atomic|evidence|signs?|proof)|didn't|hasn't|without|neither|false|fake|hoax|mislead\w*|debunk\w*|fact[- ]check\w*|rumou?rs?|conspirac\w*|claims? that|unproven|ai[- ]generated|deepfake|nega\w*|nunca|n[ãa]o|sem|falso|falsa|boato\w*)\b",
        r"\b(?:discuss\w*|call(?:s|ed|ing)? for|claims?|claimed|weigh\w*|brac(?:e|es|ed|ing)|plott?\w*|pressur\w*|push(?:es|ing|ed)?|ask(?:s|ed|ing)|approv\w*|justif\w*|poll\w*|depict\w*|pictur\w*|images?|photo\w*|maps?|targets|places|nearly|almost|like|as if|event of|response in|effects?|consequences|implications|decoding|condemn\w*|conjur\w*|invok\w*|need for|an option|recalls?|hacker\w*|hacked|apologi[sz]\w*|justice|lawful)\b",
        r"\b(?:ped(?:e|em|ir|ido|idos|indo|iu)|descart\w*|pergunta\w*|discut\w*|pesquisa\w*|ensina\w*|mostra\w*|mapa|imagem|foto\w*|quase|como se|recad\w*|protest\w*|manifesta[çc]\w*)\b",
        r"\b(?:new|newest|novo|nova) (?:[\w'-]+ ){0,2}?(?:nuclear|missile|submarine|m[íi]ssil|submarino)\b|\b(?:unarmed|inert|non-nuclear|submarine-launched|sea-launched|silos?|launch ?pads?|vandenberg|minuteman|pacific|pac[íi]fico|into (?:the )?(?:sea|ocean)|f-35\w*|b-2|b-52|b61\S*|asmpa\S*|rafales?|missile bases?|air force (?:fires|launches|tests?)|commander)\b",
        r"\b(?:how|why|when|where|who|which|here's|como|por ?qu[eê]|quando|onde|quem|what(?! we know)|o que(?! (?:se|j[áa]) sabe))\b",
        r"\b(?:opinion|analysis|analysts?|experts?|explain\w*|editorial|review|column|podcast|quiz|guide|tips|lessons?|stud(?:y|ies)|research\w*|scientists?|professor|especialistas?|an[áa]lise|estudo\w*|cientistas?|entenda|veja)\b",
        r"\b(?:movies?|films?|series|netflix|hbo|games?|gamers?|novels?|books?|episode|trailer|season|actor|director|documentary|fallout|comic|anime|filme|s[ée]rie|livro|jogo|document[áa]rio)\b",
        r"\bnuclear (?:attack|strike)[- ](?:submarines?|subs?|missions?|fighters?|capab\w+|group|force|on (?:trump|his|her|parents|democrats|republicans))\b",
        r"\bnuclear[- ](?:capable|powered|armed|ready|related|tipped|power|plants?|reactors?|submarines?|facilit\w+|sites?|programmes?|programs?|deal|enrichment|fusion|energy|industry|waste|medicine|stocks?|testing|test|deterren\w+|arsenal|umbrella|forces?|triad|posture|option|threat\w*|war\b)",
        r"\b(?:usina|reator|instala[çc]\w+|central|submarino\w*|programa|acordo|energia) nuclear\w*|\bcapa(?:z|zes|cidade)\b",
        r"\b(?:asteroids?|comet|star|sun|galaxy|cosmic|space|mars|moon|stocks?|shares|market|bitcoin|hurricanes?|metaphor\w*|verbal|satire|onion)\b",
    )),
    re.IGNORECASE,
)

OFFICIAL_RE = re.compile(
    r"\b(?:ballistic missile|missile (?:threat|attack|strike|inbound)|(?:inbound|incoming) missiles?|"
    r"nuclear (?:attack|strike|detonation|explosion|blast|weapon|bomb|missile))",
    re.IGNORECASE,
)
OFFICIAL_CLEAR_RE = re.compile(
    r"\b(?:false alarm|no (?:\w+ ){0,3}threat|this is (?:only )?a test|exercise|has (?:ended|been cancell?ed)|all clear)\b",
    re.IGNORECASE,
)


def now() -> float:
    return datetime.now(timezone.utc).timestamp()


def plain(title: str) -> str:
    text = re.sub(r"[‘’´`]", "'", title or "")
    text = re.sub(r"[“”\"]|(?<!\w)'|'(?!\w)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def reports_strike(title: str) -> bool:
    text = plain(title)
    return bool(STRIKE_RE.search(text)) and not TALK_RE.search(text)


def official_alarm(feature: dict[str, Any]) -> dict[str, Any] | None:
    p = feature.get("properties") or {}
    if p.get("status") != "Actual" or p.get("messageType") not in ("Alert", "Update"):
        return None
    text = " ".join(str(p.get(k) or "") for k in ("headline", "description", "instruction"))
    if not OFFICIAL_RE.search(text) or OFFICIAL_CLEAR_RE.search(text):
        return None
    where = str(p.get("areaDesc") or "the United States")
    return {
        "external_id": f"official|{p.get('id') or feature.get('id')}",
        "title": f"NUCLEAR ALARM: official US warning for {where}"[:300],
        "summary": f"{p.get('event')}: {(p.get('description') or p.get('headline') or '').strip()}"[:1200],
        "link": "https://www.weather.gov/alerts",
        "raw": {"official": True, "id": p.get("id")},
    }


def parse_items(body: bytes) -> list[dict[str, Any]]:
    root = ET.fromstring(body)
    out = []
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        row: dict[str, Any] = {"title": "", "link": "", "published": None, "source": ""}
        for child in el:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "title":
                row["title"] = "".join(child.itertext()).strip()
            elif tag == "link":
                row["link"] = (child.text or child.get("href") or "").strip()
            elif tag in ("pubDate", "date", "published", "updated") and row["published"] is None:
                row["published"] = sources._parse_rss_date((child.text or "").strip())
            elif tag == "source":
                row["source"] = child.get("url") or ""
                name = (child.text or "").strip()
                if name and row["title"].endswith(f" - {name}"):
                    row["title"] = row["title"][: -len(name) - 3]
        if row["title"]:
            out.append(row)
    return out


def publisher(url: str) -> str | None:
    host = re.sub(r"^[a-z]+://", "", url.lower()).split("/")[0].split(":")[0]
    labels = host.split(".")
    for start in range(len(labels) - 1):
        name = PUBLISHERS.get(".".join(labels[start:]))
        if name:
            return name
    return None


class Feed:
    def __init__(self, name: str, outlet: str | None, url: str) -> None:
        self.name = name
        self.outlet = outlet
        self.url = url
        self.headers: dict[str, str] = {}
        self.titles: set[tuple[str, str]] | None = None
        self.fails = 0
        self.wait_until = 0.0
        self.last_ok = 0.0

    def failed(self, at: float, hinted: float | None = None) -> None:
        self.fails += 1
        wait = min(BACKOFF_CAP, INTERVAL * 2 ** min(self.fails - 1, 10))
        self.wait_until = at + max(wait, min(hinted or 0, BACKOFF_CAP)) * (1 + 0.2 * random.random())

    def absorb(self, items: list[dict[str, Any]], at: float) -> list[dict[str, Any]]:
        self.fails = 0
        self.wait_until = 0.0
        self.last_ok = at
        first = self.titles is None
        known = self.titles or set()
        current: set[tuple[str, str]] = set()
        found = []
        for it in items:
            outlet = self.outlet or publisher(it["source"])
            if outlet is None:
                continue
            key = (outlet, plain(it["title"]).lower())
            current.add(key)
            if key in known or not reports_strike(it["title"]):
                continue
            published = it["published"]
            if first:
                # At startup every title looks new, so only its own date can say whether it is news.
                if published is None or at - published > FRESH:
                    continue
                seen = min(published, at)
            else:
                # A live page keeps the date it was opened, so a changed headline counts from when it changed.
                if published is not None and at - published > RESURFACED:
                    continue
                seen = at
            found.append({"outlet": outlet, "title": it["title"], "key": key[1], "link": it["link"], "at": seen})
        self.titles = current | (known if len(known) < 5000 else set())
        return found


def corroborated(sightings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = sorted(sightings, key=lambda s: s["at"])
    for i, first in enumerate(rows):
        group = [first]
        for other in rows[i + 1:]:
            if other["at"] - first["at"] > WINDOW:
                break
            # Two sites running the same agency headline are one report, not two.
            if other["outlet"] not in {g["outlet"] for g in group} and other["key"] not in {g["key"] for g in group}:
                group.append(other)
        if len(group) >= 2:
            return group
    return []


def news_alarm(group: list[dict[str, Any]]) -> dict[str, Any]:
    first = group[0]
    return {
        "external_id": f"news|{int(first['at'])}|{first['outlet']}",
        "title": f"NUCLEAR ALARM: {first['title']}"[:300],
        "summary": "\n".join(f"{g['outlet']}: {g['title']}" for g in group[:6]),
        "link": first["link"],
        "raw": {"official": False, "outlets": [g["outlet"] for g in group]},
    }


class Monitor:
    def __init__(self, conn_factory) -> None:
        self.conn = conn_factory
        self.feeds = [Feed(name, outlet, url) for name, (outlet, url) in FEEDS.items()]
        self.nws = Feed("nws", "nws", NWS_URL)
        self.sightings: list[dict[str, Any]] = []

    async def get(self, client: httpx.AsyncClient, feed: Feed, at: float) -> httpx.Response | None:
        if at < feed.wait_until:
            return None
        try:
            r = await client.get(feed.url, headers=feed.headers)
            if r.status_code == 304:
                feed.fails = 0
                feed.last_ok = at
                return None
            if r.status_code != 200:
                feed.failed(at, sources._retry_after_seconds(r))
                log.warning("feed %s answered %s", feed.name, r.status_code)
                return None
        except httpx.HTTPError as exc:
            feed.failed(at)
            log.warning("feed %s failed: %s", feed.name, type(exc).__name__)
            return None
        feed.headers = {
            ask: r.headers[given]
            for ask, given in (("If-None-Match", "etag"), ("If-Modified-Since", "last-modified"))
            if given in r.headers
        }
        return r

    async def read_feed(self, client: httpx.AsyncClient, feed: Feed, at: float) -> list[dict[str, Any]]:
        r = await self.get(client, feed, at)
        if r is None:
            return []
        try:
            items = parse_items(r.content)
        except ET.ParseError as exc:
            feed.failed(at)
            log.warning("feed %s does not parse: %s", feed.name, exc)
            return []
        return feed.absorb(items, at)

    async def read_official(self, client: httpx.AsyncClient, at: float) -> list[dict[str, Any]]:
        r = await self.get(client, self.nws, at)
        if r is None:
            return []
        try:
            features = r.json().get("features") or []
        except ValueError:
            self.nws.failed(at)
            return []
        self.nws.last_ok = at
        self.nws.fails = 0
        return [alarm for alarm in map(official_alarm, features) if alarm]

    def answering(self, at: float) -> int:
        return len({f.outlet or f.name for f in self.feeds if at - f.last_ok < 3 * INTERVAL + 60})

    async def look(self) -> dict[str, int]:
        at = now()
        limits = httpx.Timeout(20.0)
        async with httpx.AsyncClient(timeout=limits, headers={"User-Agent": poller.USER_AGENT}, follow_redirects=True) as client:
            official, *news = await asyncio.gather(
                self.read_official(client, at), *(self.read_feed(client, f, at) for f in self.feeds)
            )
        for found in news:
            self.sightings.extend(found)
        for s in (s for found in news for s in found):
            log.warning("headline reports a strike: %s: %s", s["outlet"], s["title"])
        self.sightings = [s for s in self.sightings if at - s["at"] <= FRESH]
        raised = 0
        for alarm in official:
            raised += raise_alarm(self.conn, alarm, at)
        group = corroborated(self.sightings)
        if group:
            raised += raise_alarm(self.conn, news_alarm(group), at)
        answering = self.answering(at)
        self.note(answering)
        await self.report_blindness(answering, at)
        return {"answering": answering, "sightings": len(self.sightings), "raised": raised}

    def note(self, answering: int) -> None:
        error = None if answering >= MIN_ANSWERING else f"only {answering} news outlets answer"
        c = self.conn()
        try:
            c.execute("UPDATE watchers SET last_polled_at = ?, last_error = ? WHERE kind = ?", (poller.now_iso(), error, KIND))
        finally:
            c.close()

    async def report_blindness(self, answering: int, at: float) -> None:
        if answering >= MIN_ANSWERING:
            stats.set_meta(self.conn, "nuclear_blind_since", "")
            return
        since = float(stats.get_meta(self.conn, "nuclear_blind_since") or 0)
        if not since:
            stats.set_meta(self.conn, "nuclear_blind_since", str(at))
            return
        told = float(stats.get_meta(self.conn, "nuclear_blind_told") or 0)
        if at - since < BLIND_AFTER or at - told < BLIND_REPEAT:
            return
        text = f"only {answering} news outlets answer, so the nuclear alarm could miss an attack"
        if await inbox.broadcast(text, title="nuclear alarm is blind", level="alert"):
            stats.set_meta(self.conn, "nuclear_blind_told", str(at))


def watcher(c) -> Any:
    return c.execute("SELECT * FROM watchers WHERE kind = ? ORDER BY id LIMIT 1", (KIND,)).fetchone()


def is_test(row: Any) -> bool:
    return (row["tags"] or "") == "test"


def raise_alarm(conn_factory, alarm: dict[str, Any], at: float) -> int:
    c = conn_factory()
    try:
        w = watcher(c)
        if w is None or not w["enabled"]:
            return 0
        last = c.execute(
            "SELECT * FROM events WHERE watcher_id = ? AND COALESCE(tags, '') != 'test' ORDER BY id DESC LIMIT 1",
            (w["id"],),
        ).fetchone()
        if last is not None:
            if last["acked_at"] is None:
                return 0
            cooldown = OFFICIAL_COOLDOWN if alarm["raw"]["official"] else NEWS_COOLDOWN
            if at - sources._parse_rss_date(last["received_at"]) < cooldown:
                return 0
        before = c.total_changes
        poller._insert_event(c, w["id"], alarm)
        raised = c.total_changes - before
    finally:
        c.close()
    if raised:
        log.error("ALARM RAISED: %s", alarm["title"])
    return raised


def raise_test(conn_factory) -> dict[str, Any] | None:
    c = conn_factory()
    try:
        w = watcher(c)
        if w is None:
            return None
        poller._insert_event(c, w["id"], {
            "external_id": f"test|{time.time_ns()}",
            "title": "TEST: this is only a test of the nuclear alarm",
            "summary": f"nothing happened. it stops when you accept it, or by itself after {TEST_SECONDS // 60} minutes",
            "tags": "test",
            "raw": {"official": False, "test": True},
        })
        return active(c)
    finally:
        c.close()


def expire_tests(c) -> None:
    cutoff = datetime.fromtimestamp(now() - TEST_SECONDS, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    c.execute(
        "UPDATE events SET acked_at = ? WHERE acked_at IS NULL AND tags = 'test' AND received_at <= ? "
        "AND watcher_id IN (SELECT id FROM watchers WHERE kind = ?)",
        (poller.now_iso(), cutoff, KIND),
    )


def active(c) -> dict[str, Any] | None:
    # A real alarm outranks a test, or a test pressed later would hide it.
    row = c.execute(
        "SELECT e.* FROM events e JOIN watchers w ON w.id = e.watcher_id "
        "WHERE w.kind = ? AND w.enabled = 1 AND w.push = 1 AND e.acked_at IS NULL "
        "ORDER BY COALESCE(e.tags, '') = 'test', e.id DESC LIMIT 1",
        (KIND,),
    ).fetchone()
    if row is None:
        return None
    return {
        "event": row["id"],
        "watcher": row["watcher_id"],
        "title": row["title"],
        "text": row["summary"] or "",
        "link": row["link"] or None,
        "since": row["received_at"],
        "test": is_test(row),
    }


def state(conn_factory) -> dict[str, Any] | None:
    c = conn_factory()
    try:
        expire_tests(c)
        return active(c)
    finally:
        c.close()


async def wait_state(conn_factory, known: int | None, wait: float) -> dict[str, Any]:
    deadline = time.monotonic() + min(max(wait, 0.0), WAIT_MAX)
    while True:
        alarm = state(conn_factory)
        current = alarm["event"] if alarm else 0
        if known is None or current != known or time.monotonic() >= deadline:
            return {"event": current, "alarm": alarm}
        await asyncio.sleep(WAIT_STEP)


async def deliver(conn_factory) -> bool | None:
    alarm = state(conn_factory)
    if alarm is None or not inbox.enabled():
        return None
    c = conn_factory()
    try:
        w = watcher(c)
        row = c.execute("SELECT * FROM events WHERE id = ?", (alarm["event"],)).fetchone()
    finally:
        c.close()
    if row["notified_at"]:
        return None
    if not await inbox.push_event(w, {k: row[k] for k in ("id", "title", "summary", "link")}):
        return False
    stamp = poller.now_iso()
    c = conn_factory()
    try:
        c.execute("UPDATE events SET notified_at = ?, last_reminder_at = ? WHERE id = ?", (stamp, stamp, row["id"]))
    finally:
        c.close()
    stats.set_meta(conn_factory, "last_push_at", stamp)
    return True


def bootstrap(conn_factory, create_watch) -> None:
    c = conn_factory()
    try:
        if watcher(c) is not None:
            return
        # Deleting the watch is a decision; a restart must not bring the siren back.
        if c.execute("SELECT 1 FROM meta WHERE key = 'nuclear_registered'").fetchone():
            return
        watch_id = create_watch(c, CONDITION)
        c.execute(
            "INSERT INTO watchers (kind, target, name, created_at, push, requires_ack, condition, watch_id) "
            "VALUES (?, '*', 'nuclear alarm', ?, 1, 1, ?, ?)",
            (KIND, poller.now_iso(), CONDITION, watch_id),
        )
        c.execute("INSERT INTO meta (key, value) VALUES ('nuclear_registered', ?)", (poller.now_iso(),))
    finally:
        c.close()


async def deliver_forever(conn_factory) -> None:
    wait = WAIT_STEP
    while True:
        try:
            failed = await deliver(conn_factory) is False
        except Exception as exc:
            log.exception("alarm delivery error: %s", exc)
            failed = True
        wait = min(wait * 2, 30.0) if failed else WAIT_STEP
        await asyncio.sleep(wait)


_monitor: Monitor | None = None
_looking = asyncio.Lock()


async def look(conn_factory) -> dict[str, int]:
    global _monitor
    async with _looking:
        if _monitor is None:
            _monitor = Monitor(conn_factory)
        return await _monitor.look()


async def run_forever(conn_factory) -> None:
    log.info("nuclear alarm watching %s feeds every %ss", len(FEEDS) + 1, INTERVAL)
    while True:
        try:
            result = await asyncio.wait_for(look(conn_factory), timeout=120)
            log.info("nuclear look %s", json.dumps(result))
        except Exception as exc:
            log.exception("nuclear look error: %s", exc)
        await asyncio.sleep(INTERVAL)
