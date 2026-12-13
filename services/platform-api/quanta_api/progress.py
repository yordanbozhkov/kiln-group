"""Builder progress: experience, levels, badges and setup quests (docs/kiln/specs/03-game-ui-components.md, section 6).

Everything here is counted from things the local database recorded when they happened: build jobs, runtime
launches, project revisions and published releases. Nothing is estimated, nothing can be bought, and there are
no streaks or timers. The functions are pure: they take the recorded facts and return the same answer every time.

Facts (see Store.progress_facts):
    worlds     build jobs that succeeded          {project_id, revision, at, checked, biome}
    failed     build jobs whose Kiln Check failed {project_id, revision, at}
    published  releases published locally         {project_id, revision, at}
    launches   runtime windows that started       {kind, project_id, at}      kind: play | playtest | editor
    edits      revisions made by changing a game  {project_id, at}
Games that Kiln installed itself (the showcases) are left out before the facts reach this module.
"""
from __future__ import annotations

XP_FIRST_WORLD = 100
XP_WORLD = 20
WORLDS_PER_DAY = 5
XP_CHECK = 50
XP_RELEASE = 80
XP_QUEST = 25
XP_PLAY_RECEIVED = 5          # needs play tracking, which does not exist: always 0 until it does

TITLES = ("Apprentice", "Potter", "Kiln keeper", "Master builder", "Legend")
QUESTS = (
    {"id": "fire", "title": "Fire your first world", "description": "Build this game so there is a world to stand in.",
     "action": "Open Game Studio", "studio": "game"},
    {"id": "walk", "title": "Walk into it", "description": "Start a playtest and look around.",
     "action": "Open Playtest", "studio": "playtest"},
    {"id": "change", "title": "Change one thing", "description": "Edit a rule, an objective or the world. It becomes a new revision.",
     "action": "Open Gameplay Studio", "studio": "gameplay"},
    {"id": "play", "title": "Play it", "description": "Play a finished build from its game page.",
     "action": "Open the game page", "studio": "game"},
    {"id": "ship", "title": "Ship a release", "description": "Publish a build to Discover on this computer.",
     "action": "Open Publish", "studio": "publish"},
)
BADGES = (
    {"id": "first-fire", "name": "First fire", "description": "Fire your first world.", "need": 1},
    {"id": "first-release", "name": "First release", "description": "Publish your first release.", "need": 1},
    {"id": "five-worlds", "name": "Five worlds", "description": "Fire worlds in five different projects.", "need": 5},
    {"id": "every-biome", "name": "Every biome", "description": "Fire a world in every biome that is ready.", "need": 0},
    {"id": "check-perfect", "name": "Check perfect", "description": "Publish 10 releases whose revision never failed Kiln Check.", "need": 10},
)


def threshold(level: int) -> int:
    """Total experience needed for a level: 100, 300, 600, 1000 ..."""
    return 100 * level * (level + 1) // 2


def level_for(xp: int) -> int:
    level = 0
    while threshold(level + 1) <= xp:
        level += 1
    return level


def title_for(level: int) -> str:
    return TITLES[min(level // 5, len(TITLES) - 1)]


def _day(stamp: str) -> str:
    return stamp[:10]          # stored stamps are UTC ISO 8601, so the first ten characters are the UTC day


def quest_state(facts: dict, project_id: str | None = None) -> list[dict]:
    """The five setup quests, for one project or (project_id None) for the builder across every project."""
    def mine(rows: list[dict]) -> list[dict]:
        return [r for r in rows if project_id is None or r["project_id"] == project_id]

    def first(rows: list[dict]) -> str | None:
        stamps = sorted(r["at"] for r in rows)
        return stamps[0] if stamps else None
    launches = mine(facts["launches"])
    done_at = {
        "fire": first(mine(facts["worlds"])),
        "walk": first([l for l in launches if l["kind"] in ("playtest", "editor")]),
        "change": first(mine(facts["edits"])),
        "play": first([l for l in launches if l["kind"] == "play"]),
        "ship": first(mine(facts["published"])),
    }
    return [dict(q, done=done_at[q["id"]] is not None, done_at=done_at[q["id"]]) for q in QUESTS]


def experience(facts: dict) -> list[dict]:
    """Every award, oldest first: {at, source, xp, project_id}. The level is the sum; nothing else adds to it."""
    awards: list[dict] = []
    worlds = sorted(facts["worlds"], key=lambda w: w["at"])
    per_day: dict[str, int] = {}
    checked: set[str] = set()
    for index, world in enumerate(worlds):
        if index == 0:
            awards.append({"at": world["at"], "source": "first_world", "xp": XP_FIRST_WORLD, "project_id": world["project_id"]})
        day = _day(world["at"])
        per_day[day] = per_day.get(day, 0) + 1
        if per_day[day] <= WORLDS_PER_DAY:
            awards.append({"at": world["at"], "source": "world", "xp": XP_WORLD, "project_id": world["project_id"]})
        if world["checked"] and world["project_id"] not in checked:
            checked.add(world["project_id"])
            awards.append({"at": world["at"], "source": "check", "xp": XP_CHECK, "project_id": world["project_id"]})
    shipped: set[tuple[str, int]] = set()
    for release in sorted(facts["published"], key=lambda r: r["at"]):
        key = (release["project_id"], release["revision"])
        if key not in shipped:
            shipped.add(key)
            awards.append({"at": release["at"], "source": "release", "xp": XP_RELEASE, "project_id": release["project_id"]})
    for quest in quest_state(facts):
        if quest["done"]:
            awards.append({"at": quest["done_at"], "source": "quest", "xp": XP_QUEST, "project_id": None})
    return sorted(awards, key=lambda a: a["at"])


def badges(facts: dict, ready_biomes: list[str]) -> list[dict]:
    worlds = sorted(facts["worlds"], key=lambda w: w["at"])
    published = sorted(facts["published"], key=lambda r: r["at"])
    failed = {(f["project_id"], f["revision"]) for f in facts["failed"]}

    def nth_distinct(rows: list[dict], key, count: int) -> tuple[int, str | None]:
        seen: list = []
        when = None
        for row in rows:
            if key(row) not in seen:
                seen.append(key(row))
                if len(seen) == count:
                    when = row["at"]
        return len(seen), when
    out = []
    for badge in BADGES:
        need = badge["need"]
        if badge["id"] == "first-fire":
            have, when = len(worlds), worlds[0]["at"] if worlds else None
        elif badge["id"] == "first-release":
            have, when = nth_distinct(published, lambda r: (r["project_id"], r["revision"]), 1)
        elif badge["id"] == "five-worlds":
            have, when = nth_distinct(worlds, lambda w: w["project_id"], need)
        elif badge["id"] == "every-biome":
            need = len(ready_biomes)
            have, when = nth_distinct([w for w in worlds if w["biome"] in ready_biomes], lambda w: w["biome"], need)
        else:
            clean = [r for r in published if (r["project_id"], r["revision"]) not in failed]
            have, when = nth_distinct(clean, lambda r: (r["project_id"], r["revision"]), need)
        earned = need > 0 and have >= need
        out.append({"id": badge["id"], "name": badge["name"], "description": badge["description"], "art": "badge." + badge["id"],
                    "earned": earned, "earned_at": when if earned else None, "have": min(have, need), "need": need})
    return out


SOURCE_LABELS = {
    "first_world": ("First world fired", "%d, once" % XP_FIRST_WORLD),
    "world": ("Worlds fired", "%d each, the first %d a day count" % (XP_WORLD, WORLDS_PER_DAY)),
    "check": ("Kiln Check passed for the first time on a project", "%d, once per project" % XP_CHECK),
    "release": ("Releases published", "%d, once per project revision" % XP_RELEASE),
    "quest": ("Setup quests completed", "%d, once each" % XP_QUEST),
}


def profile(facts: dict, ready_biomes: list[str]) -> dict:
    awards = experience(facts)
    xp = sum(a["xp"] for a in awards)
    level = level_for(xp)
    floor, ceiling = threshold(level), threshold(level + 1)
    sources = []
    for source, (label, rule) in SOURCE_LABELS.items():
        rows = [a for a in awards if a["source"] == source]
        sources.append({"id": source, "label": label, "rule": rule, "count": len(rows), "xp": sum(a["xp"] for a in rows)})
    quests = quest_state(facts)
    return {
        "xp": xp, "level": level, "title": title_for(level),
        "next": {"level": level + 1, "title": title_for(level + 1), "at_xp": ceiling, "from_xp": floor, "remaining": ceiling - xp},
        "counts": {"worlds_fired": len(facts["worlds"]),
                   "releases_shipped": len({(r["project_id"], r["revision"]) for r in facts["published"]}),
                   # Plays by other people are not tracked (nothing leaves this computer), so there is no number to show.
                   "plays_received": None},
        "plays_tracked": False,
        "sources": sources,
        "badges": badges(facts, ready_biomes),
        "quests": {"done": sum(1 for q in quests if q["done"]), "total": len(quests),
                   "items": [{"id": q["id"], "title": q["title"], "done": q["done"], "done_at": q["done_at"]} for q in quests]},
        "last_award_at": awards[-1]["at"] if awards else None,
    }
