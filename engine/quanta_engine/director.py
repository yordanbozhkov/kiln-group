"""Kiln Director (formerly Game Director): deterministic local development provider.

This is NOT a general-purpose AI. It matches documented keywords, fills a blueprint from parameterised
templates and reports everything it could not interpret. Unsupported or conflicting requests produce
explicit diagnostics or a required choice, never an invented implementation.
"""
from __future__ import annotations

import copy
import re

from . import CATALOGUE_VERSION, GENERATOR_VERSION, RUNTIME_VERSION, SCHEMA_VERSION
from . import blueprints, catalogue
from .canonical import canonical_hash, clean_text
from .reading import Reading
from .worldgen import Rng, World, generate_cached

PROVIDER = {"id": "local-deterministic", "label": "Deterministic development provider", "ai": False,
            "cost_per_job": 0, "note": "Keyword and template matching only. No model is called."}

# The first two words of each genre are its own name (with_preset reads only those as a request for the genre).
BIOMES = {
    "forest": ["forest", "woods", "woodland", "pine", "pines", "wilderness", "grove", "backwoods", "timberland"],
    "island": ["island", "isle", "islet", "coast", "coastal", "beach", "shore", "seashore", "ocean", "sea", "tropical", "atoll",
               "lagoon", "archipelago"],
    "industrial": ["industrial", "factory", "facility", "warehouse", "sector", "refinery", "depot", "power plant",
                   "chemical plant", "processing plant", "yard", "scrapyard", "junkyard", "foundry", "workshop", "steelworks"],
}
GENRES = {
    "survival": ["survival", "survive", "craft", "crafting", "camp", "campsite", "gather", "gathering", "chop", "forage"],
    "exploration": ["exploration", "explore", "exploring", "expedition", "rescue", "signal", "discover", "search", "radio",
                    "beacon", "transmitter", "lighthouse"],
    "scavenging": ["scavenging", "scavenge", "scavenger", "loot", "looting", "salvage", "supplies", "extract", "extraction",
                   "scrap run", "heist"],
}
LIGHTING = {
    "dusk": ["dusk", "sunset", "evening", "twilight", "golden hour", "sundown"],
    "overcast": ["overcast", "cloudy", "fog", "foggy", "mist", "misty", "gloomy", "grey", "gray", "hazy"],
    # Bare "day" / "days" is not here: "survive 3 days" and "a fun day out" say nothing about the light.
    "day": ["daytime", "daylight", "sunny", "noon", "midday", "morning", "bright", "sunshine", "by day", "during the day"],
}
MODIFIERS = {
    "size_512": ["large", "huge", "big", "vast", "enormous", "massive", "512"],
    "size_256": ["small", "compact", "tiny", "256"],
    "dense": ["dense", "thick", "lush", "overgrown", "lots of trees", "many trees", "full of trees", "heavily wooded"],
    "sparse": ["sparse", "barren", "bare", "few trees", "treeless", "hardly any trees"],
    "hilly": ["hilly", "hills", "mountain", "mountainous", "rugged", "steep"],
    "flat": ["flat", "plain", "plains"],
    "hostile": ["enemy", "enemies", "hostile", "hostiles", "drone", "drones", "sentry", "sentries", "guard", "guards", "guarded",
                "turret", "turrets",
                "combat", "fight", "fighting", "battle"],
    # Words that ask for a game with nothing to fight. They are read the same way as "no enemies".
    "peaceful": ["peaceful", "non-violent", "nonviolent", "pacifist", "cozy", "cosy", "calm"],
    # Survival needs (improvement plan 3.9, experimental): hunger and cold, only in survival games.
    "needs": ["hunger", "hungry", "starve", "starving", "food", "eat", "eating", "cold", "freezing", "warmth",
              "keep warm", "stay warm", "temperature", "survival needs"],
    # Words for the gentle walk: exploring and picking things up, nothing to fight or craft. They choose that game
    # when the description names no kind of game itself. The keepsakes it collects are named here too.
    "gentle": ["walk", "walking", "stroll", "strolling", "wander", "wandering", "hike", "hiking", "ramble", "relaxing",
               "relaxed", "leisurely", "picking", "flower", "flowers", "wildflower", "wildflowers", "shell", "shells",
               "seashell", "seashells", "offcut", "offcuts", "keepsake", "keepsakes"],
}
# Tables whose long words may be matched one slip away ("forrest", "survivel"). Shown to the builder as read that way.
CLOSE_TABLES = ("biome", "genre", "lighting")
WORLD_SIZES = (256, 512)
UNSUPPORTED = [
    (["multiplayer", "co-op", "coop", "pvp", "online", "battle royale", "lan", "with friends", "with my friends", "two players",
      "2 players", "split screen"], "Multiplayer isn't supported yet. Games are single-player and offline."),
    (["vehicle", "car", "driving", "drive", "racing", "race", "boat", "ship", "raft", "plane", "helicopter", "bike", "train",
      "truck"], "Vehicles can't be driven or sailed yet, and there is no racing."),
    (["gun", "guns", "shooter", "rifle", "firearm", "firearms", "shooting", "bow", "bows", "rifles", "pistol", "pistols", "ranged"], "Ranged weapons aren't supported yet. Combat is basic melee only."),
    (["base building", "construction", "build a base", "shelter placement", "build a cabin", "build a house", "build a fort",
      "hut", "treehouse", "fortress"], "Construction (placing your own buildings) isn't supported yet (planned module)."),
    (["thirst", "thirsty", "stamina"], "Thirst and stamina aren't supported yet. Survival games can have hunger and cold (experimental)."),
    (["dialogue", "story", "conversation", "conversations", "companions"], "Quests with dialogue aren't supported yet. Objectives are collect, craft, reach and defeat."),
    (["magic", "spell", "spells", "wizard"], "Magic systems aren't supported yet."),
    (["zombie", "monster", "dragon", "alien", "robot", "ghost", "skeleton", "bandit", "pirate", "soldier", "boss"],
     "The only hostiles are a patrolling sentry drone and, in big scavenging maps, a sentry turret (experimental)."),
    (["animal", "wildlife", "deer", "wolf", "wolves", "bear", "boar", "bird", "fish", "fishing", "hunt", "hunting", "pet", "cat",
      "dog", "horse", "dinosaur", "creature", "insect", "bug"], "Animals and creatures aren't supported yet."),
    (["farming", "farm", "gardening", "garden", "crop", "crops", "cooking", "cook", "recipe book"],
     "Farming, gardening and cooking aren't supported yet."),
    (["obby", "obstacle course", "parkour", "platformer", "puzzle", "tycoon", "simulator", "dating sim", "horror", "tower defense",
      "tower defence", "fps", "roguelike", "sandbox", "minigame", "minigames", "sports", "football", "rhythm", "card game",
      "strategy", "stealth"],
     "That kind of game isn't supported yet. Kiln builds first-person survival, exploration and scavenging games."),
    (["npc", "npcs", "villager", "character creator", "customise my character", "customize my character", "avatar", "skin",
      "outfit"], "Other characters and character customisation aren't supported yet."),
    (["music", "soundtrack", "voice acting", "cutscene", "cutscenes"], "Custom music, voices and cutscenes aren't supported yet."),
    (["night", "midnight", "dark"], "Night lighting isn't supported yet. Day, overcast and dusk are available."),
    (["rain", "rainy", "snow", "snowy", "snowstorm", "storm", "stormy", "thunderstorm", "blizzard", "weather"], "Weather isn't supported yet."),
    (["voxel", "destructible", "destruction", "mining", "mine", "dig", "terraform"], "Destructible or voxel terrain isn't supported yet."),
    (["economy", "trading", "trade", "trader", "shop", "shops", "money", "currency", "merchant"], "Economy and trading aren't supported yet."),
    (["third person", "third-person"], "Third-person view isn't supported yet. Games are first-person."),
    (["rpg", "leveling", "skills", "skill tree", "xp"], "RPG progression isn't supported yet."),
    (["desert", "arctic", "city", "town", "village", "space", "underwater", "cave", "dungeon", "swamp", "jungle", "lava",
      "volcano", "tundra", "castle", "school", "house", "mansion", "moon", "mars"],
     "That setting isn't supported yet. Choose forest, island or industrial."),
    (["swim", "swimming", "fly", "flying", "climb", "climbing", "glide", "gliding"], "Swimming, flying and climbing aren't supported yet."),
]
MODULE_DEFAULTS = {"movement": {"walk_speed": 4.5, "sprint_speed": 7.5, "jump_height": 1.1}, "interaction": {"range_m": 3},
                   "attributes": {"max_health": 100}, "inventory": {"capacity_kg": 30}, "combat": {"damage": 12}}
DEFAULT_BIOME_FOR_GENRE = {"survival": "forest", "exploration": "island", "scavenging": "industrial"}
DEFAULT_GENRE_FOR_BIOME = {v: k for k, v in DEFAULT_BIOME_FOR_GENRE.items()}

TEMPLATES = [
    {"id": "forest-survival", "name": "Forest survival", "genre": "survival", "biome": "forest",
     "summary": "Gather wood, stone and fibre, craft a camp kit and reach the clearing.",
     "params": {"biome": "forest", "genre": "survival"}},
    {"id": "island-exploration", "name": "Island exploration", "genre": "exploration", "biome": "island",
     "summary": "Recover signal components across an island, then reach the tower and the rescue point.",
     "params": {"biome": "island", "genre": "exploration"}},
    {"id": "industrial-scavenging", "name": "Industrial scavenging", "genre": "scavenging", "biome": "industrial",
     "summary": "Recover supplies and an access card from a guarded yard, then reach the exit.",
     "params": {"biome": "industrial", "genre": "scavenging", "hostile": True}},
]


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9\- ]+", " ", text.lower()) + " "


def _edit_words(text: str) -> str:
    """Like _words, but keeps decimal points inside numbers ("1.5") so edit values are read exactly."""
    return " " + re.sub(r"[^a-z0-9\-. ]+|\.(?!\d)|(?<!\d)\.", " ", text.lower()) + " "


def _find(haystack: str, terms: list[str]) -> str | None:
    """The first of `terms` that the text asks for: whole words, plurals included, and not after "no" or "not"."""
    hit = Reading(haystack).find(terms)
    return hit["term"] if hit else None


def _vocabulary() -> set[str]:
    """Every single word any table knows. A known word is never bent into another one by close matching."""
    words: set[str] = set()
    for table in (BIOMES, GENRES, LIGHTING, MODIFIERS):
        for terms in table.values():
            for term in terms:
                words.update(term.split(" "))
    for terms, _message in UNSUPPORTED:
        for term in terms:
            words.update(term.split(" "))
    for kind in blueprints.themes().values():
        for theme in kind.values():
            for term in theme["words"]:
                words.update(term.split(" "))
    return words


_VOCABULARY = _vocabulary()
_SIZE_UNITS = {"km": 1000.0, "kilometre": 1000.0, "kilometer": 1000.0, "kilometres": 1000.0, "kilometers": 1000.0,
               "m": 1.0, "metre": 1.0, "meter": 1.0, "metres": 1.0, "meters": 1.0, "mile": 1609.0, "miles": 1609.0}
NOTE_LANGUAGE = {"code": "language", "message": "Kiln could not read this description. It reads English only for now. "
                                                "Write it in English, or choose from the steps and presets instead."}
NOTE_NOTHING = {"code": "nothing_matched", "message": "Nothing in the description matched something Kiln can build yet. "
                                                      "The game below comes from the choices, not from the description."}


def read_description(prompt: str) -> dict:
    """Everything the keyword interpreter can say about a description, before any choice or default is applied:

    asked        {field: {"value", "matched", "close"}}   settings the words ask for (one value per field)
    several      {field: [(value, matched), ...]}        fields where the words ask for more than one value
    refused      [{"field", "value", "matched"}]         settings the words rule out ("no enemies", "not a forest")
    unsupported  [{"term", "message"}]                   things Kiln cannot build, and numbers it does not read
    unrecognised [word, ...]                             other words that changed nothing
    notes        [{"code", "message"}]                   the description is not English / nothing matched
    """
    reading = Reading(prompt, _VOCABULARY)
    asked: dict[str, dict] = {}
    several: dict[str, list] = {}
    refused: list[dict] = []
    for field, table in (("biome", BIOMES), ("genre", GENRES), ("lighting", LIGHTING)):
        hits = []
        for value, terms in table.items():
            hit = reading.find(terms, close=field in CLOSE_TABLES)
            if hit:
                hits.append((value, hit))
            no = reading.refused(terms)
            if no and not hit:
                refused.append({"field": field, "value": value, "matched": no["written"]})
        exact = [h for h in hits if not h[1]["close"]]
        hits = exact or hits                      # a word that is spelled right outranks one that is only close
        if len(hits) == 1:
            asked[field] = {"value": hits[0][0], "matched": hits[0][1]["written"], "close": hits[0][1]["close"]}
        elif len(hits) > 1:
            several[field] = [(value, hit["written"]) for value, hit in sorted(hits, key=lambda h: h[1]["start"])]
    mods = {key: reading.find(terms) for key, terms in MODIFIERS.items()}
    no_mods = {key: reading.refused(terms) for key, terms in MODIFIERS.items()}
    for big, small, field, values in (("size_512", "size_256", "size_m", (512, 256)), ("dense", "sparse", "vegetation_density", (0.85, 0.2)),
                                      ("hilly", "flat", "elevation_m", (22, 4))):
        if mods[big] and not mods[small]:
            asked[field] = {"value": values[0], "matched": mods[big]["written"], "close": False}
        elif mods[small] and not mods[big]:
            asked[field] = {"value": values[1], "matched": mods[small]["written"], "close": False}
        elif mods[big] and mods[small]:
            several[field] = [(values[0], mods[big]["written"]), (values[1], mods[small]["written"])]
        elif no_mods[big] and not no_mods[small]:          # "no hills", "not too big": the other side was asked for
            asked[field] = {"value": values[1], "matched": "no " + no_mods[big]["written"], "close": False}
        elif no_mods[small] and not no_mods[big]:
            asked[field] = {"value": values[0], "matched": "no " + no_mods[small]["written"], "close": False}
    # Enemies: asked for, or ruled out ("no enemies", "peaceful"). Ruled out wins when both are written.
    if no_mods["hostile"] or mods["peaceful"]:
        refused.append({"field": "hostile", "value": True, "matched": (no_mods["hostile"] or mods["peaceful"])["written"]})
    elif mods["hostile"]:
        asked["hostile"] = {"value": True, "matched": mods["hostile"]["written"], "close": False}
    if no_mods["needs"]:
        refused.append({"field": "needs", "value": "hunger and cold", "matched": no_mods["needs"]["written"]})
    elif mods["needs"]:
        asked["needs"] = {"value": True, "matched": mods["needs"]["written"], "close": False}
    # Themes (3.2): one closed list per kind. A theme is read when exactly one of its kind is named and not ruled
    # out; guards only when enemies were not ruled out.
    for kind, rows in blueprints.themes().items():
        if kind == "guard" and any(r["field"] == "hostile" for r in refused):
            continue
        hits = [(tid, hit) for tid, row in rows.items() if (hit := reading.find(row["words"]))]
        if len(hits) == 1:
            asked["theme_" + kind] = {"value": hits[0][0], "matched": hits[0][1]["written"], "close": False}
    if (mods["gentle"] or mods["peaceful"]) and "hostile" not in asked:
        asked["gentle"] = {"value": True, "matched": (mods["peaceful"] or mods["gentle"])["written"], "close": False,
                           "words": [m["written"] for m in reading.matches(MODIFIERS["gentle"]) if not m["negated"]]}
    # Every unsupported word that was written is named (not only the first of its kind), in the order written.
    spans: list[tuple[int, int, str, str]] = []
    # A vehicle that is only how the story begins ("my boat sank", "after the plane crash") is not a request to
    # drive one. It is said back as a story detail, not as something left out.
    backstory = bool(reading.find(_WRECK_WORDS)) and not Reading(prompt).find(_USE_WORDS)
    story: list[str] = []
    for terms, message in UNSUPPORTED:
        for hit in reading.matches(terms):
            if hit["negated"]:
                continue
            if backstory and hit["written"].lower() in _STORY_VEHICLES:
                if hit["written"] not in story:
                    story.append(hit["written"])
                continue
            spans.append((hit["start"], -hit["length"], hit["written"], message))
    unsupported, covered, named = [], set(), set()
    for start, neg_length, written, message in sorted(spans):
        cells = set(range(start, start - neg_length))
        if cells & covered or written in named:
            continue
        covered |= cells
        named.add(written)
        unsupported.append({"term": written, "message": message})
    # Numbers are not read as counts. A world size beyond what exists and any "N things" are said out loud, not
    # quietly rounded.
    for number in reading.numbers():
        unit = number["unit"]
        if unit in _SIZE_UNITS:
            metres = number["value"] * _SIZE_UNITS[unit]
            reading.mark(number["start"], 2)
            if metres > max(WORLD_SIZES):
                asked.setdefault("size_m", {"value": 512, "matched": number["written"], "close": False})
                unsupported.append({"term": number["written"], "message": "The largest world is 512 m across. This one will be 512 m."})
            elif metres not in WORLD_SIZES:
                unsupported.append({"term": number["written"], "message": "Worlds are 256 m or 512 m across. Other sizes aren't supported yet."})
            else:
                asked["size_m"] = {"value": int(metres), "matched": number["written"], "close": False}
                several.pop("size_m", None)
        elif number["value"] > 1 and unit not in ("players", "player"):
            reading.mark(number["start"], 2)
            unsupported.append({"term": number["written"], "message": "Counts in a description aren't read yet. How many there "
                                                                      "are comes from the kind of game."})
    unrecognised = reading.unrecognised()
    notes = []
    if story:
        notes.append({"code": "story_detail", "terms": story,
                      "message": "%s %s read as part of the story. Nothing in the game can be driven, sailed or flown yet."
                                 % (" and ".join('"%s"' % s for s in story), "is" if len(story) == 1 else "are")})
    if reading.language() == "other" and not asked and not several:
        notes.append(dict(NOTE_LANGUAGE))
        unrecognised = []
    elif not asked and not several:
        notes.append(dict(NOTE_NOTHING))
    return {"asked": asked, "several": several, "refused": refused, "unsupported": unsupported,
            "unrecognised": unrecognised, "notes": notes}


_WRECK_WORDS = ["sank", "sunk", "sinks", "sinking", "crash", "crashed", "crashes", "wreck", "wrecked", "wreckage", "shipwreck",
                "shipwrecked", "stranded", "marooned", "washed up", "washed ashore", "ran aground", "broke down", "rescue",
                "rescued", "capsized"]
_USE_WORDS = ["drive", "driving", "sail", "sailing", "fly", "flying", "pilot", "ride", "riding", "race", "racing", "steer",
              "repair", "fix", "rebuild"]
_STORY_VEHICLES = {"boat", "ship", "raft", "plane", "helicopter", "car", "truck", "train", "bike"}


def _understanding(asked: bool, left_out: bool) -> str:
    """full: the words were read and nothing was left out. partial: something was read and something was not.
    none: nothing in the description changed anything."""
    if not asked:
        return "none"
    return "partial" if left_out else "full"


_FIELD_WORDS = {"biome": "setting", "genre": "kind of game", "lighting": "time of day", "size_m": "world size",
                "vegetation_density": "amount of vegetation", "elevation_m": "kind of terrain"}


def interpret(prompt: str, choices: dict | None = None) -> dict:
    """Map a prompt to blueprint parameters. Returns status ok | choice_required with full transparency."""
    choices = choices or {}
    read = read_description(prompt)
    asked, refused = read["asked"], read["refused"]
    interpreted, needed = [], []
    unsupported = list(read["unsupported"])
    params: dict = {}

    def keyword(field: str, value, hit: dict) -> None:
        interpreted.append({"field": field, "value": value, "source": "close_match" if hit["close"] else "keyword",
                            "matched": hit["matched"]})
    for field, table in (("biome", BIOMES), ("genre", GENRES), ("lighting", LIGHTING)):
        chosen = choices.get(field)
        if chosen in table:
            params[field] = chosen
            interpreted.append({"field": field, "value": chosen, "source": "choice", "matched": None})
        elif field in asked:
            params[field] = asked[field]["value"]
            keyword(field, params[field], asked[field])
        elif field in read["several"]:
            options = read["several"][field]
            needed.append({"field": field, "options": [value for value, _ in options],
                           "reason": "The description mentions more than one %s (%s). Choose one."
                                     % (field, ", ".join(written for _, written in options))})
    # A calm walk, picking flowers, collecting shells: the gentle exploration game, when the words name a setting and
    # no other game type. Without a setting they choose nothing, and the walk words are said back as unused.
    if "gentle" in asked and params.get("genre", "exploration") == "exploration" and "genre" not in read["several"] \
            and "hostile" not in asked and "biome" in params:
        if "genre" not in params:
            params["genre"] = "exploration"
            keyword("genre", "exploration", asked["gentle"])
        params["gentle"] = True
    if "biome" not in params and "genre" not in params and not any(c["field"] in ("biome", "genre") for c in needed):
        needed.append({"field": "template", "options": [t["id"] for t in TEMPLATES],
                       "reason": "Nothing in the description matched a supported biome or game type. Choose a template to start from."})
        template = next((t for t in TEMPLATES if t["id"] == choices.get("template")), None)
        if template:
            needed.pop()
            params.update(template["params"])
            interpreted.append({"field": "template", "value": template["id"], "source": "choice", "matched": None})
    if "gentle" in asked and not params.get("gentle"):
        read["unrecognised"] = read["unrecognised"] + [w for w in asked["gentle"]["words"] if w not in read["unrecognised"]]
    extras = {"unrecognised": read["unrecognised"], "notes": read["notes"],
              "negated": [dict(r, value="enemies" if r["field"] == "hostile" else r["value"]) for r in refused]}
    ruled_out = {(r["field"], r["value"]) for r in refused}

    def details() -> None:
        """Size, vegetation, terrain and enemies. Read even while a choice is still open, so nothing the words
        asked for goes missing between the question and the answer."""
        for field in ("size_m", "vegetation_density", "elevation_m"):
            if field in asked:
                params[field] = asked[field]["value"]
                keyword(field, params[field], asked[field])
            elif field in read["several"]:
                unsupported.append({"term": " and ".join(written for _, written in read["several"][field]),
                                    "message": "The description asks for two different values for the %s, so neither was used."
                                               % _FIELD_WORDS[field]})
        if ("hostile", True) in ruled_out or params.get("gentle"):
            params.pop("hostile", None)
            params["peaceful"] = True
            interpreted.append({"field": "hostile", "value": "none", "source": "keyword",
                                "matched": next((r["matched"] for r in refused if r["field"] == "hostile"),
                                                asked.get("gentle", {}).get("matched"))})
        elif "hostile" in asked or params.get("hostile"):
            params["hostile"] = True
            interpreted.append({"field": "hostile", "value": "guards (experimental)",
                                "source": "keyword" if "hostile" in asked else "template",
                                "matched": asked["hostile"]["matched"] if "hostile" in asked else None})
        if "needs" in asked:
            params["needs"] = True          # kept either way: the builder adds needs only to a survival game
            if params.get("genre") == "survival":
                interpreted.append({"field": "needs", "value": NEEDS_LABEL, "source": "keyword", "matched": asked["needs"]["matched"]})
            elif params.get("genre"):
                unsupported.append({"term": asked["needs"]["matched"], "message": NEEDS_ONLY_SURVIVAL})
        for kind in ("collect", "guard"):
            hit = asked.get("theme_" + kind)
            # Kept in the parameters either way (New game choices may make it count, and the builder ignores a theme it
            # cannot use), but said back only when this game uses it: a collect theme in the gentle walk, a guard
            # theme where there are enemies.
            if hit:
                params.setdefault("theme", {})[kind] = hit["value"]
                if params.get("gentle") if kind == "collect" else params.get("hostile"):
                    interpreted.append(theme_entry(kind, hit["value"], "keyword", hit["matched"]))
    if needed:
        details()
        return {"status": "choice_required", "provider": PROVIDER, "interpreted": interpreted,
                "unsupported": unsupported, "choices": needed, "params": params,
                "understanding": _understanding(bool(asked or read["several"]), True), **extras}

    def default(field: str, preferred: str, table: dict) -> None:
        # A default never picks something the description ruled out ("not a forest") while another value exists.
        value = preferred if (field, preferred) not in ruled_out else next((v for v in table if (field, v) not in ruled_out), preferred)
        params[field] = value
        interpreted.append({"field": field, "value": value, "source": "default", "matched": None})
    if "biome" not in params:
        default("biome", DEFAULT_BIOME_FOR_GENRE[params["genre"]], BIOMES)
    if "genre" not in params:
        default("genre", DEFAULT_GENRE_FOR_BIOME[params["biome"]], GENRES)
    if "lighting" not in params:
        default("lighting", "day", LIGHTING)
    details()
    params["seed"] = int(canonical_hash({"prompt": prompt.strip().lower(), "choices": choices})[:7], 16)
    left_out = bool(unsupported or read["unrecognised"])
    return {"status": "ok", "provider": PROVIDER, "interpreted": interpreted, "unsupported": unsupported,
            "choices": [], "params": params, "understanding": _understanding(bool(asked), left_out), **extras}


NEEDS_LABEL = "hunger and cold (experimental)"
NEEDS_ONLY_SURVIVAL = "Hunger and cold are only in survival games (experimental)."


def theme_entry(kind: str, theme_id: str, source: str, matched: str | None) -> dict:
    """How a read theme is said back on Review: "Theme: sea shells, from 'shells'"."""
    return {"field": "theme_" + kind, "value": blueprints.themes()[kind][theme_id]["label"], "theme": theme_id,
            "source": source, "matched": matched}


def with_preset(prompt: str, params: dict, interpretation: dict) -> dict:
    """Read a first description next to New game choices. The choices are fixed: the description may only add what
    they leave open (terrain and vegetation), and anything in it that disagrees with a choice is listed as a
    conflict, never applied silently. `params` are the blueprint parameters compiled from the preset.

    The result also says what was read: `understood` lists the words that agree with a choice, `unrecognised` the
    words that changed nothing, and `understanding` is full, partial or none.
    """
    read = read_description(prompt)
    asked = read["asked"]
    conflicts, understood = [], []

    def conflict(field: str, mentioned: object, matched: str, kept: object, says: str = "mentions") -> None:
        conflicts.append({"field": field, "mentioned": mentioned, "matched": matched, "kept": kept,
                          "message": "The description %s %s, but the choices on this page say %s. The game uses the choices. "
                                     "Change the choice if you meant the description."
                                     % (says, matched, str(kept).replace("_", " "))})

    def agrees(field: str, value: object, matched: str, close: bool = False) -> None:
        understood.append({"field": field, "value": value, "matched": matched, "close": close})
    for field in ("biome", "lighting"):
        options = [(asked[field]["value"], asked[field]["matched"], asked[field]["close"])] if field in asked else \
            [(value, written, False) for value, written in read["several"].get(field, [])]
        for value, written, close in options:
            if value != params.get(field):
                conflict(field, value, written, params.get(field))
            else:
                agrees(field, value, written, close)
    genre_read = Reading(prompt, _VOCABULARY)
    genre_named = False
    for value, terms in GENRES.items():
        hit = genre_read.find(terms[:2], close=True)       # only the genre's own name, not its everyday verbs
        if hit and value != params["genre"]:
            conflict("genre", value, hit["written"], params["genre"])
            genre_named = True
        elif hit:
            agrees("genre", value, hit["written"], hit["close"])
            genre_named = True
    if not genre_named and asked.get("genre", {}).get("value") == params["genre"]:
        agrees("genre", params["genre"], asked["genre"]["matched"], asked["genre"]["close"])
    size = int(params.get("size_m", 256))
    if "size_m" in asked:
        if asked["size_m"]["value"] != size:
            conflict("size_m", str(asked["size_m"]["value"]), asked["size_m"]["matched"], "%d m" % size)
        else:
            agrees("size_m", size, asked["size_m"]["matched"])
    has_combat = "combat" in (params.get("loops") or [])
    no_enemies = next((r for r in read["refused"] if r["field"] == "hostile"), None)
    if no_enemies and has_combat:
        conflicts.append({"field": "loops", "mentioned": "no combat", "matched": no_enemies["matched"], "kept": "combat",
                          "message": "The description rules out %s, but the choices on this page include combat. The game uses "
                                     "the choices. Change the choice if you meant the description." % no_enemies["matched"]})
    elif no_enemies:
        agrees("loops", "no combat", no_enemies["matched"])
    elif "hostile" in asked and not has_combat:
        conflict("loops", "combat", asked["hostile"]["matched"], "no combat")
    elif "hostile" in asked:
        agrees("loops", "combat", asked["hostile"]["matched"])
    added = {k: v for k, v in interpretation.get("params", {}).items() if k in ("vegetation_density", "elevation_m", "theme")}
    if "theme" in added:
        loops = set(params.get("loops") or [])
        gentle = params.get("genre") == "exploration" and "gathering" in loops and not loops & {"crafting", "combat"}
        added["theme"] = {k: v for k, v in added["theme"].items() if (gentle if k == "collect" else has_combat)}
        if not added["theme"]:
            added.pop("theme")
    shown = [i for i in interpretation.get("interpreted", []) if i["field"] in added and i["field"] != "theme"]
    hosted_read = bool(interpretation.get("provider", {}).get("ai"))
    if "needs" in asked and params.get("genre") == "survival":
        added["needs"] = True
        agrees("needs", NEEDS_LABEL, asked["needs"]["matched"])
    elif "needs" in asked:
        read["unsupported"].append({"term": asked["needs"]["matched"], "message": NEEDS_ONLY_SURVIVAL})
    elif interpretation.get("params", {}).get("needs") and params.get("genre") == "survival":
        added["needs"] = True               # read by the hosted model
        agrees("needs", NEEDS_LABEL, "")
    shown += [theme_entry(kind, tid, "keyword" if "theme_" + kind in asked else ("hosted_ai" if hosted_read else "keyword"),
                          asked.get("theme_" + kind, {}).get("matched")) for kind, tid in added.get("theme", {}).items()]
    for item in shown:
        agrees(item["field"], item["value"], item.get("matched") or "", item.get("source") == "close_match")
    # Unsupported terms may come from a hosted model; what the words say about counts and sizes always comes from here.
    unsupported = list(interpretation.get("unsupported", []))
    seen = {u["term"].lower() for u in unsupported}
    unsupported += [u for u in read["unsupported"] if u["term"].lower() not in seen]
    hosted = bool(interpretation.get("provider", {}).get("ai"))
    unrecognised = [] if hosted else read["unrecognised"]
    notes = [] if hosted else [n for n in read["notes"]
                               if n["code"] in ("language", "story_detail") or not (understood or conflicts)]
    # What the words ruled out ("no enemies", "not a forest"), whether or not the choices agree.
    negated = [dict(r, value="enemies" if r["field"] == "hostile" else r["value"]) for r in read["refused"]]
    return {"status": "ok", "provider": interpretation["provider"], "interpreted": shown,
            "unsupported": unsupported, "conflicts": conflicts, "choices": [],
            "understood": understood, "unrecognised": unrecognised, "notes": notes, "negated": negated,
            "understanding": _understanding(bool(understood or conflicts), bool(conflicts or unsupported or unrecognised)),
            "params": added, **({"fallback": interpretation["fallback"]} if "fallback" in interpretation else {})}


# ---- blueprint construction ---------------------------------------------------------------------------
#
# Every game is built from the same parts, chosen by general rules on the genre, the loops, the biome, the map size
# and the lighting. Nothing here looks at a preset id or a title: two presets differ only through those parameters.
#   tools        the crafted tool opens content: trees need the axe, the card locker needs the pry bar
#   use steps    the last step of a chain is done at a marker (light the campfire, send the signal, open the gate)
#   time limit   dusk games run against a visible clock, sized from the length of the route (never for a gentle game)
#   sentries     one per 256 m of map side when combat is on, placed around what they guard, different for each seed
#   map size     distances grow with the map; a 512 m map adds nodes, an optional cache and a halfway marker
#   caches       optional caches off the route with a useful reward; first aid kits where there is combat
#   coast        on an island, things that are found (parts, supplies, shells) lie along the shore

# Genre and biome content: content/blueprints/*.json, read through blueprints.py.
SHORE_BAND_M = 16.0             # "on the shore": water within this distance
TIME_LIMIT_MIN_S = 600
TIME_LIMIT_MAX_S = 3600
TIME_LIMIT_FACTOR = 10          # the limit is this many times the estimated direct run (see _direct_run_seconds)
SPRINT_M_PER_S = 7.5            # movement module default; the estimate assumes it


def _module(mid: str, config: dict | None = None) -> dict:
    return {"id": mid, "version": "1.0.0", "config": config or {}}


def _item(item_id: str, name: str, weight: float, tags: list[str], max_stack: int = 50) -> dict:
    return {"id": item_id, "name": name, "max_stack": max_stack, "weight_kg": weight, "tags": tags}


def _unit(turn: float) -> tuple[float, float]:
    """cos and sin of `turn` (0..1 of a full circle) by a rational parameterisation, independent of libm rounding."""
    t = (turn % 1.0) * 4.0
    quadrant, f = int(t) % 4, t - int(t)
    c, s = (1 - f * f) / (1 + f * f), 2 * f / (1 + f * f)
    for _ in range(quadrant):
        c, s = -s, c
    return c, s


class _Placer:
    """Chooses reachable, dry, unobstructed positions at requested distances from spawn."""

    def __init__(self, world: World, seed: int):
        self.world = world
        self.rng = Rng(seed, 911)
        self.taken: list[tuple[float, float]] = []
        self.sx, self.sz = world.spawn_cm[0] / 100.0, world.spawn_cm[2] / 100.0

    def _ok(self, x: float, z: float, spacing: float) -> bool:
        w = self.world
        if not w.in_bounds(x, z, 6.0) or w.inside_structure(x, z, 2.0):
            return False
        water = w.water_m()
        if water is not None and w.height_m(x, z) < water + 0.6:
            return False
        if abs(w.height_m(x + 1, z) - w.height_m(x - 1, z)) > 1.0 or abs(w.height_m(x, z + 1) - w.height_m(x, z - 1)) > 1.0:
            return False
        if any((x - tx) ** 2 + (z - tz) ** 2 < spacing * spacing for tx, tz in self.taken):
            return False
        i, j = w.vertex(x, z)
        return bool(w.reachable()[j * w.n + i])

    def on_shore(self, x: float, z: float) -> bool:
        """True when open water lies within SHORE_BAND_M of the point (always False in a world without water)."""
        w = self.world
        water = w.water_m()
        if water is None:
            return False
        for k in range(8):
            c, s = _unit(k / 8.0)
            px, pz = x + c * SHORE_BAND_M, z + s * SHORE_BAND_M
            if not w.in_bounds(px, pz, 0.0) or w.height_m(px, pz) < water:
                return True
        return False

    def place(self, min_d: float, max_d: float, spacing: float = 5.0) -> list[float]:
        for attempt in range(600):
            widen = 1.0 + attempt / 200.0
            d = min_d + self.rng.unit() * (max_d * widen - min_d)
            c, s = _unit(self.rng.unit())
            x = float(round(self.sx + d * c))
            z = float(round(self.sz + d * s))
            if self._ok(x, z, spacing):
                self.taken.append((x, z))
                return [x, 0, z]
        raise ValueError("could not find a reachable placement %s-%sm from spawn" % (min_d, max_d))

    def place_shore(self, min_d: float, max_d: float, spacing: float = 5.0) -> list[float]:
        """A position on the shore: anywhere along the coast, at least `min_d` from spawn. Falls back to an ordinary
        placement in the same distance band when the world has no reachable shore there."""
        if self.world.water_m() is not None:
            limit = 0.5 * self.world.size - 6.0
            for _ in range(1500):
                d = min_d + self.rng.unit() * (limit - min_d)
                c, s = _unit(self.rng.unit())
                x = float(round(self.sx + d * c))
                z = float(round(self.sz + d * s))
                if self._ok(x, z, spacing) and self.on_shore(x, z):
                    self.taken.append((x, z))
                    return [x, 0, z]
        return self.place(min_d, max_d, spacing)

    def place_near(self, x0: float, z0: float, min_r: float, max_r: float, spacing: float = 3.0) -> list[float] | None:
        """A position in a ring around a point, in a direction the seed decides. None when nothing fits."""
        for attempt in range(200):
            r = min_r + self.rng.unit() * (max_r - min_r) * (1.0 + attempt / 100.0)
            c, s = _unit(self.rng.unit())
            x = float(round(x0 + r * c))
            z = float(round(z0 + r * s))
            if self._ok(x, z, spacing):
                self.taken.append((x, z))
                return [x, 0, z]
        return None


def _entity(eid: str, asset: str, kind: str, pos: list[float], item: str | None = None, qty: int | None = None,
            rot: int = 0, **extra: object) -> dict:
    e = {"id": eid, "asset_id": asset, "kind": kind, "position": pos, "rotation_deg": [0, rot, 0], "scale": [1, 1, 1]}
    if item is not None:
        e["item_id"], e["quantity"] = item, qty
    e.update({k: v for k, v in extra.items() if v is not None})
    return e


def _objective(oid: str, otype: str, target: str, quantity: int, label: str) -> dict:
    return {"id": oid, "type": otype, "target_id": target, "quantity": quantity, "label": label}


def _notify(rid: str, event: str, condition: dict, message: str) -> dict:
    return {"id": rid, "event": event, "condition": condition, "action": {"type": "notify", "message": message[:100]},
            "frequency": "once_per_session"}


def _direct_run_seconds(spec: dict) -> float:
    """A rough time for a player who knows where everything is and sprints the whole way: the straight-line route
    through the objectives in order, plus a moment for every interaction. The time limit is a multiple of this.
    Kiln Check measures the real scripted run; tests keep the limit several times longer than that measurement."""
    import math
    x, z = float(spec["world"]["spawn"][0]), float(spec["world"]["spawn"][2])
    sprint = next((m["config"].get("sprint_speed", SPRINT_M_PER_S) for m in spec["modules"] if m["id"] == "movement"), SPRINT_M_PER_S)
    left = {e["id"]: int(e.get("quantity", 0)) for e in spec["entities"]}
    by_id = {e["id"]: e for e in spec["entities"]}
    metres, actions = 0.0, 0
    for o in spec["objectives"]:
        stops: list[dict] = []
        if o["type"] == "collect":
            need = o["quantity"]
            sources = [e for e in spec["entities"] if e.get("item_id") == o["target_id"] and left[e["id"]] > 0]
            while need > 0 and sources:
                e = min(sources, key=lambda s: (s["position"][0] - x) ** 2 + (s["position"][2] - z) ** 2)
                sources.remove(e)
                take = min(need, left[e["id"]])
                left[e["id"]] -= take
                need -= take
                actions += take if e["kind"] == "resource" else 1
                metres += math.hypot(e["position"][0] - x, e["position"][2] - z)
                x, z = e["position"][0], e["position"][2]
        elif o["type"] in ("reach", "use", "defeat") and o["target_id"] in by_id:
            stops = [by_id[o["target_id"]]]
            actions += 6 if o["type"] == "defeat" else 1
        else:
            actions += 1
        for e in stops:
            metres += math.hypot(e["position"][0] - x, e["position"][2] - z)
            x, z = e["position"][0], e["position"][2]
    return metres * 1.3 / max(1.0, float(sprint)) + actions * 1.5


def _time_limit(spec: dict, label: str, message: str) -> dict:
    seconds = _direct_run_seconds(spec) * TIME_LIMIT_FACTOR
    seconds = int(min(TIME_LIMIT_MAX_S, max(TIME_LIMIT_MIN_S, -(-seconds // 60) * 60)))
    return {"seconds": seconds, "label": label, "message": message}


def build_blueprint(project_id: str, title: str, params: dict, description: str = "") -> dict:
    """Build a complete, valid game spec for the given parameters (deterministic for identical input).

    `params["loops"]` is set only by the New game choices (a preset). It lists the game loops the builder picked:
    gathering and crafting add their module, world content, a recipe and quest steps; combat adds sentries and
    first aid kits; without quests the game keeps a single goal. Without `loops` each genre gets its standard set.
    """
    biome, genre = params["biome"], params["genre"]
    loops = None if params.get("loops") is None else set(params["loops"])
    size = int(params.get("size_m", 256))
    seed = int(params.get("seed", 1)) % 2147483647
    lighting = params.get("lighting", "day")
    world_cfg = {
        "seed": seed, "generator_version": GENERATOR_VERSION, "catalogue_version": CATALOGUE_VERSION,
        "size_m": size, "biome": biome,
        "elevation_m": params.get("elevation_m", blueprints.biomes()[biome]["elevation_m"]),
        "vegetation_density": params.get("vegetation_density", blueprints.biomes()[biome]["vegetation_density"]),
        "lighting": lighting, "spawn": [0, 0, 0],
    }
    world = generate_cached(world_cfg)
    placer = _Placer(world, seed)
    far = 0.34 * size
    k = size / 256.0                    # distances given in metres below are for a 256 m map
    big = size >= 512
    more = 2 if big else 0              # extra resource nodes on a large map
    modules = [_module("movement", {"walk_speed": 4.5, "sprint_speed": 7.5, "jump_height": 1.1}),
               _module("interaction", {"range_m": 3}), _module("inventory", {"capacity_kg": 30}),
               _module("objectives"), _module("rules")]
    items, recipes, entities, objectives, rules = [], [], [], [], []
    hostile = bool(params.get("hostile")) if loops is None else "combat" in loops
    extra_gathering = (loops is not None and "gathering" in loops and genre != "survival"   # survival always gathers
                       or loops is None and bool(params.get("gentle")) and genre == "exploration")
    extra_crafting = loops is not None and "crafting" in loops and genre != "survival"
    # The gentle walk: exploration with gathering, nothing to craft and nothing to fight.
    gentle = genre == "exploration" and extra_gathering and not extra_crafting and not hostile
    coastal = world.water_m() is not None
    found = placer.place_shore if coastal else placer.place    # where found things (parts, supplies, shells) lie
    guard_points: list[str] = []        # entity ids a sentry stands near, in order
    stash_item, stash_qty = "", 0       # what an optional cache gives
    waypoint: tuple[str, str, str] | None = None   # (entity id, objective id, label) of the halfway marker on a large map
    limit_text = ("Dark in", "Night fell before you were done.")

    def before(objective_id: str, new: dict) -> None:
        objectives.insert(next(i for i, o in enumerate(objectives) if o["id"] == objective_id), new)

    # The genre's content comes from its table (content/blueprints/<genre>.json); the biome table fills what
    # differs per biome. Everything below is the same for every genre.
    table_name = blueprints.table_for(genre, gentle)
    theme = params.get("theme") if isinstance(params.get("theme"), dict) else {}
    t = blueprints.fill(blueprints.table(table_name), blueprints.theme_vars(biome, theme))
    wood_asset = blueprints.biomes()[biome]["wood_asset"]
    loop_on = {"gathering": extra_gathering, "crafting": extra_crafting}

    def distance(d: list, n: int, scaled: bool) -> float:
        # [metres, metres per node, share of far, share of far per node], evaluated in this order on purpose: it is
        # the order the hand-written builder used, so every position stays the same to the bit.
        return (d[0] + n * d[1]) * (k if scaled else 1) + n * far * d[3] + far * d[2]

    def place_all(specs: list[dict]) -> None:
        for e in specs:
            total = int(e["count"][0] + int(more * e["count"][1])) if "count" in e else 1
            for n in range(total):
                asset = e["asset"][n % len(e["asset"])] if isinstance(e["asset"], list) \
                    else wood_asset if e["asset"] == "@wood_asset" else e["asset"]
                where = found if e["at"] == "found" else placer.place
                scaled = bool(e.get("scale"))
                pos = where(distance(e["min"], n, scaled), distance(e["max"], n, scaled), e.get("spacing", 5.0))
                entities.append(_entity(e["id"] % (n + 1) if "count" in e else e["id"], asset, e["kind"], pos,
                                        e.get("item"), e.get("quantity"), **copy.deepcopy(e.get("extra", {}))))

    def add_recipes(listed: list[dict]) -> None:
        for r in listed:
            inputs = [{"item_id": i["item_id"], "quantity": i["quantity"]} for i in r["inputs"]
                      if "with_loop" not in i or loop_on[i["with_loop"]]]
            recipes.append({"id": r["id"], "inputs": inputs, "output": dict(r["output"])})

    def add_part(part: dict) -> None:
        modules.extend(_module(m["id"], copy.deepcopy(m.get("config"))) for m in part.get("modules", []))
        items.extend(_item(i["id"], i["name"], i["weight_kg"], list(i["tags"]), i.get("max_stack", 50)) for i in part.get("items", []))
        add_recipes(part.get("recipes", []))
        place_all(part.get("entities", []))

    add_part(t)
    objectives = [dict(o) for o in t["objectives"]]
    rules = [_notify(r["id"], r["event"], copy.deepcopy(r["condition"]), r["message"]) for r in t["rules"]]
    for loop in ("gathering", "crafting"):
        part = t.get("loops", {}).get(loop)
        if part is None or not loop_on[loop]:
            continue
        add_part(part)
        for step in part.get("objectives_before", []):
            before(step["before"], dict(step["objective"]))
        for oid, label in part.get("relabel", {}).items():
            next(o for o in objectives if o["id"] == oid)["label"] = label
        for eid, item in part.get("requires", {}).items():
            next(e for e in entities if e["id"] == eid)["requires_item"] = item
    guard_points = list(t["guard_points"])
    stash = t["stash"]["with_gathering"] if extra_gathering and "with_gathering" in t["stash"] else t["stash"]
    stash_item, stash_qty = stash["item"], stash["quantity"]
    waypoint = (t["waypoint"]["id"], t["waypoint"]["objective"], t["waypoint"]["label"])
    clock = t["time_limit"].get("by_biome", {}).get(biome, t["time_limit"])
    limit_text = (clock["label"], clock["message"])

    def first_step_at(entity_id: str) -> str:
        """The first objective done at an entity (reach, use or the item it gives)."""
        ent = next(e for e in entities if e["id"] == entity_id)
        return next(o["id"] for o in objectives
                    if o["target_id"] == entity_id or (o["type"] == "collect" and o["target_id"] == ent.get("item_id")))

    # A large map gets a halfway marker on the way to the first far point, so the walk has a middle.
    if big and waypoint is not None:
        entities.append(_entity(waypoint[0], "builtin.marker", "marker", placer.place(far * 0.3, far * 0.45, 12)))
        anchor = guard_points[0] if guard_points else next(e["id"] for e in entities if e["kind"] == "marker" and "use" in e)
        before(first_step_at(anchor), _objective(waypoint[1], "reach", waypoint[0], 1, waypoint[2]))
        if t["waypoint"].get("guarded"):
            guard_points.append(waypoint[0])

    # Optional caches off the route: two on a small map, three on a large one.
    for n in range(3 if big else 2):
        entities.append(_entity("stash_%02d" % (n + 1), "builtin.crate", "loot",
                                placer.place(far * (0.5 + 0.12 * n), far * (0.8 + 0.08 * n), 12), stash_item, stash_qty, optional=True))

    if hostile:
        if not any(m["id"] == "attributes" for m in modules):
            modules.append(_module("attributes", {"max_health": 100}))
        modules += [_module("combat", {"damage": 12}), _module("npc")]
        by_id = {e["id"]: e for e in entities}
        # New games get the patrolling drone (runtime 0.1.2). builtin.sentry stays as it was, so games saved before
        # keep loading on the runtime they declare.
        guard_assets = t.get("guard_assets", ["builtin.sentry_patrol"])
        if theme.get("guard") in blueprints.themes()["guard"]:
            guard_assets = blueprints.themes()["guard"][theme["guard"]]["assets"]
        for n, guarded in enumerate(guard_points[: 2 if big else 1]):
            gx, gz = by_id[guarded]["position"][0], by_id[guarded]["position"][2]
            spot = placer.place_near(gx, gz, 5.0, 8.0) or placer.place(far * 0.4, far * 0.6, 6)
            sentry_id = "sentry_%02d" % (n + 1)
            entities.append(_entity(sentry_id, guard_assets[n % len(guard_assets)], "npc", spot))
            kit = placer.place_near(gx, gz, 14.0, 24.0, 6.0) or placer.place(far * 0.3, far * 0.5, 6)
            entities.append(_entity("medkit_%02d" % (n + 1), "builtin.medkit", "loot", kit, heal=40))
            if loops is not None:
                before(first_step_at(guarded), _objective(
                    "defeat_sentry" if n == 0 else "defeat_sentry_%02d" % (n + 1), "defeat", sentry_id, 1, "Disable the guard"))
        # Named in the order they are met on the route, whichever guard point each one came from.
        names = {aid: a["record"]["name"].lower() for aid, a in catalogue.assets().items()}
        seen: dict[str, int] = {}
        for n, o in enumerate([o for o in objectives if o["type"] == "defeat"]):
            name = names.get(next(e["asset_id"] for e in entities if e["id"] == o["target_id"]), "guard")
            seen[name] = seen.get(name, 0) + 1
            o["id"] = "defeat_sentry" if n == 0 else "defeat_sentry_%02d" % (n + 1)
            o["label"] = "Disable the %s%s" % ("second " if seen[name] == 2 else "", name)
    # Survival needs (improvement plan 3.9, experimental): hunger and warmth, in a survival game that asks for them.
    # Food grows along the way; a few fires burn off the route. The cold comes sooner when it is overcast or dusk.
    if params.get("needs") and genre == "survival" and t.get("needs"):
        nd = t["needs"]
        if not any(m["id"] == "attributes" for m in modules):
            modules.append(_module("attributes", {"max_health": 100}))
        warmth_minutes = nd["warmth_minutes"].get(lighting, max(nd["warmth_minutes"].values()))
        modules.append(_module("survival", {"hunger_enabled": True, "thirst_enabled": False, "warmth_enabled": True,
                                            "hunger_minutes": nd["hunger_minutes"], "warmth_minutes": warmth_minutes}))
        for n in range(nd["food_count"][1 if big else 0]):
            entities.append(_entity("food_%02d" % (n + 1), nd["food_asset"], "loot",
                                    placer.place(far * (0.15 + 0.13 * n), far * (0.3 + 0.13 * n), 8), food=nd["food"]))
        for n in range(nd["fire_count"][1 if big else 0]):
            entities.append(_entity("fire_%02d" % (n + 1), nd["fire_asset"], "prop",
                                    placer.place(far * (0.25 + 0.25 * n), far * (0.4 + 0.25 * n), 10),
                                    warmth_radius_m=nd["fire_radius_m"]))
    full_route = list(objectives)           # the time limit is sized from the whole route, before steps are dropped
    if loops is not None and "quests" not in loops:
        # No quest list: the game keeps its one goal. Rules that announce other steps go with them.
        goal = t["goal"] if any(o["id"] == t["goal"] for o in objectives) else objectives[-1]["id"]
        objectives = [o for o in objectives if o["id"] == goal]
        rules = [r for r in rules if r["condition"]["type"] != "objective_is" or r["condition"].get("target_id") == goal]
        items, entities, rules = _only_what_the_goal_needs(objectives, items, recipes, entities, rules)
    spec = {
        "schema_version": SCHEMA_VERSION, "id": project_id, "revision": 1, "runtime_version": RUNTIME_VERSION,
        "title": title[:100], "genre": genre, "description": description[:2000],
        "world": world_cfg, "session": {"max_players": 1, "mode": "offline", "friendly_fire": False},
        "modules": modules, "items": items, "recipes": recipes, "entities": entities,
        "objectives": objectives, "rules": rules,
    }
    # The game declares the lowest runtime that understands it, so a newer runtime never locks out older players.
    from . import semantic
    spec["runtime_version"] = semantic.required_runtime(spec)
    # Dusk is a deadline: the game runs against a visible clock. A gentle walk never has one.
    if lighting == "dusk" and not gentle:
        spec["session"]["time_limit"] = _time_limit(dict(spec, objectives=full_route), *limit_text)
    return spec


def relayout(spec: dict, world_cfg: dict) -> dict:
    """Re-place every authored entity on a different generated world, keeping each one's distance band from
    spawn and keeping on the shore what was on the shore. Items, recipes, objectives, rules and module settings are
    untouched. A time limit grows with the map and is never shortened. Deterministic for identical input."""
    import copy
    import math
    world = generate_cached(world_cfg)
    placer = _Placer(world, int(world_cfg["seed"]))
    scale = world_cfg["size_m"] / spec["world"]["size_m"]
    ox, oz = spec["world"]["spawn"][0], spec["world"]["spawn"][2]
    limit = 0.46 * world_cfg["size_m"]
    was = None
    if world.water_m() is not None:
        try:
            was = _Placer(generate_cached(spec["world"]), int(spec["world"]["seed"]))
        except Exception:               # the old world settings no longer generate; place by distance only
            was = None
    out = copy.deepcopy(spec)
    out["world"] = copy.deepcopy(world_cfg)
    for e in out["entities"]:
        d = math.hypot(e["position"][0] - ox, e["position"][2] - oz) * scale
        lo = min(max(6.0, d - 8.0), limit - 20.0)
        hi = min(max(lo + 10.0, d + 12.0), limit)
        spacing = 10.0 if e["kind"] == "marker" else 5.0
        if was is not None and e["kind"] in ("resource", "loot") and was.on_shore(e["position"][0], e["position"][2]):
            e["position"] = placer.place_shore(min(lo, 0.25 * world_cfg["size_m"]), hi, spacing)
        else:
            e["position"] = placer.place(lo, hi, spacing)
    timer = out["session"].get("time_limit")
    if timer is not None and scale > 1.0:
        timer["seconds"] = int(min(14400, -(-timer["seconds"] * scale // 60) * 60))
    return out


def _only_what_the_goal_needs(objectives: list[dict], items: list[dict], recipes: list[dict], entities: list[dict],
                              rules: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """A game with one goal carries only what that goal needs (GD-2). Items nothing needs are left out, with the
    pickups, caches and rules that would hand them out, so nothing invites the player to collect for nothing."""
    by_id = {e["id"]: e for e in entities}
    needed = {o["target_id"] for o in objectives if o["type"] in ("collect", "craft")}
    needed |= {by_id[o["target_id"]]["requires_item"] for o in objectives
               if o["target_id"] in by_id and "requires_item" in by_id[o["target_id"]]}
    grew = True
    while grew:
        before = len(needed)
        for r in recipes:
            if r["output"]["item_id"] in needed:
                needed |= {i["item_id"] for i in r["inputs"]}
        for e in entities:
            if e.get("item_id") in needed and "requires_item" in e:
                needed.add(e["requires_item"])
        grew = len(needed) > before
    kept = [e for e in entities if "item_id" not in e or e["item_id"] in needed]
    named = needed | {e[k] for e in kept for k in ("requires_item", "bonus_item") if k in e}
    kept_rules = [r for r in rules if r["condition"].get("target_id") not in set(i["id"] for i in items) - named]
    return [i for i in items if i["id"] in named], kept, kept_rules


def change_world(spec: dict, world_cfg: dict) -> tuple[dict, bool]:
    """The one way a game's world settings change, for World Studio and Kiln Director alike (ENG-10).

    A different map size re-places everything at the same share of the map, so content spreads out on a bigger map
    instead of staying in the centre. Other changes keep positions unless the new terrain leaves something under
    water, inside a structure or out of reach; then it is re-placed too. The clock follows the light: dusk brings the
    genre's time limit (never for a gentle walk) and leaving dusk removes it. Returns the new spec and whether objects
    moved. Raises ValueError when the new world has no room for the game's objects."""
    from . import semantic
    old = spec["world"]
    moved = False
    if world_cfg["size_m"] != old["size_m"]:
        out, moved = relayout(spec, world_cfg), True
    else:
        out = copy.deepcopy(spec)
        out["world"] = copy.deepcopy(world_cfg)
        diags, _ = semantic.validate_full(out)
        if semantic.has_errors(diags):
            out, moved = relayout(spec, world_cfg), True
    session = out["session"]
    was_dusk, is_dusk = old.get("lighting") == "dusk", world_cfg.get("lighting") == "dusk"
    if was_dusk and not is_dusk:
        session.pop("time_limit", None)
    elif is_dusk and not was_dusk and "time_limit" not in session:
        gentle = out["genre"] == "exploration" and any("keepsake" in i["tags"] for i in out["items"])
        try:
            clock = blueprints.table(blueprints.table_for(out["genre"], gentle))["time_limit"]
        except blueprints.BlueprintError:
            clock = None                      # a genre without a content table keeps no clock
        if clock is not None and not gentle:
            clock = clock.get("by_biome", {}).get(world_cfg["biome"], clock)
            session["time_limit"] = _time_limit(out, clock["label"], clock["message"])
    return out, moved


def default_title(params: dict) -> str:
    return "%s %s" % (params["biome"].capitalize(), params["genre"])


# ---- project edit proposals (Kiln Director command tools) ----------------------------------------------

_NUM = r"(-?\d+(?:\.\d+)?)(?![\w.])"           # a whole number token: "1e9" or "1.2.3" is not read as 1
SUPPORTED_EDITS = [
    "set walk speed to 5", "set sprint speed to 9", "set jump height to 1.5", "set inventory capacity to 40",
    "set health to 150", "set interaction range to 4", "set damage to 20", "make it dusk / day / overcast",
    "set vegetation density to 0.8", "more trees / fewer trees", "set elevation to 20", "new seed / set seed to 1234",
    "set world size to 512", "move <entity id> to X, Z", "add a crate / barrel / rock / tree at X, Z",
    "delete <entity id>", "rename the game to <title>", "disable <module> / enable crafting",
    "walk faster / jump higher / make it darker / make the world bigger", "two changes at once: set walk speed to 6 and make it dusk",
]
_DARKER = ("day", "overcast", "dusk")          # lighting from brightest to darkest
# Relative wording: (pattern, module, key, label, low, high, factor). "faster" is one step of a quarter.
_RELATIVE = [
    (r"\b(?:walk|walks|walking|move|moves|moving|player|players|go|goes)\b.*\b(faster|quicker|slower)\b|\b(faster|quicker|slower) (?:walk|walking|movement|player)\b",
     "movement", "walk_speed", "Walk speed (m/s)", 0.5, 12),
    (r"\b(?:sprint|sprints|sprinting|run|runs|running)\b.*\b(faster|quicker|slower)\b|\b(faster|quicker|slower) (?:sprint|sprinting|run|running)\b",
     "movement", "sprint_speed", "Sprint speed (m/s)", 0.5, 20),
    (r"\bjumps?\b.*\b(higher|lower)\b|\b(higher|lower) jumps?\b", "movement", "jump_height", "Jump height (m)", 0.1, 4),
    (r"\b(more|less|extra|fewer) (?:max )?(?:health|hp|hit points)\b", "attributes", "max_health", "Maximum health", 1, 10000),
    (r"\bcarry (more|less)\b|\b(bigger|larger|smaller) (?:inventory|backpack|bag)\b|\b(more|less) (?:inventory|carrying) (?:space|capacity)\b",
     "inventory", "capacity_kg", "Inventory capacity (kg)", 1, 500),
    (r"\b(more|less|extra) damage\b|\bhits? (harder|softer)\b", "combat", "damage", "Attack damage", 0, 1000),
]
_UP_WORDS = {"faster", "quicker", "higher", "more", "extra", "bigger", "larger", "harder"}


def _module_cfg(spec: dict, mid: str) -> dict | None:
    return next((m for m in spec["modules"] if m["id"] == mid), None)


def _split_request(raw: str) -> list[str]:
    """One request may hold several changes ("set walk speed to 6 and make it dusk"). A rename is never split (its
    title may hold "and" or a comma), and neither is the "X, Z" of a position."""
    rename = _RENAME_START.search(raw)
    head, tail = (raw[:rename.start()], [raw[rename.start():].strip()]) if rename else (raw, [])
    pieces = re.split(r"\s*;\s*|\s*,(?!\s*-?\d)\s*(?:and\s+|then\s+|also\s+)?|\s+(?:and then|and also|and|then|also|plus)\s+", head)
    pieces = [p.strip() for p in pieces if p and p.strip() and p.strip().lower() not in ("and", "then", "also", "please", "ok", "okay")]
    return (pieces[:5] + tail)[:6]


_RENAME_START = re.compile(r"\b(?:rename|retitle)\b|(?:^|[,;.]\s*|\band\s+|\bplease\s+)call (?:the game|this game|it|this)\b"
                           r"|^\s*call\b", re.IGNORECASE)
_RENAME = re.compile(r"\b(?:rename|retitle|call)(?: the game| this game| it| this)? (?:to |as )?(.+)$", re.IGNORECASE | re.DOTALL)
# A request about a hostile's speed, strength or numbers. Checked before the player's own settings, so "make the drones
# faster" is refused instead of changing how fast the player walks.
_HOSTILE_STAT = re.compile(r"\b(?:drone|enemy|enemies|sentry|sentries|hostile|guard)s?\b.*\b(?:speed|faster|slower|quicker|health|"
                           r"tougher|weaker|stronger|harder|softer|damage|hit|hits|move|moves|walk|walks|run|runs)\b")
_HOSTILE_COUNT = re.compile(r"\b(?:add|more|another|extra|spawn|fewer|less)\b.*\b(?:enem\w*|drones?|sentr\w*|hostiles?|guards?)\b")


def _is_hostile(entity: dict) -> bool:
    return entity["kind"] == "npc" and "sentry" in entity["asset_id"]


def _entity_named(spec: dict, words: str) -> tuple[str | None, str | None]:
    """Resolve "sentry_01", "the drone" or "the crate" to an entity id. Returns (id, None) or (None, why not)."""
    ids = {e["id"]: e for e in spec["entities"]}
    name = re.sub(r"^(?:the|a|an|that|this)\s+", "", words.strip())
    if name in ids:
        return name, None
    word = name.replace(" ", "_")
    stems = {word, word.rstrip("s")}
    found = []
    for e in spec["entities"]:
        asset = catalogue.assets().get(e["asset_id"], {})
        labels = {e["kind"], e["id"].rsplit("_", 1)[0], e["asset_id"].split(".")[-1], *e["asset_id"].split(".")[-1].split("_"),
                  *asset.get("tags", []), *str(asset.get("record", {}).get("name", "")).lower().split()}
        if _is_hostile(e):
            labels |= {"drone", "enemy", "sentry", "hostile", "guard"}
        if stems & {str(label).lower() for label in labels}:
            found.append(e["id"])
    if len(found) == 1:
        return found[0], None
    if not found:
        return None, "No entity named %s exists in this project." % name
    return None, "There are %d things that could be \"%s\": %s. Say which one by its id." % (len(found), name, ", ".join(found[:8]))


def _edit_one(spec: dict, raw: str) -> dict:
    """One change against `spec`. Returns {"commands", "changes"} or {"refused": message}."""
    t = _edit_words(raw)
    # Units after a number say nothing the field does not already say: "2.5m", "6 m/s", "40 kg", "150 hp".
    t = re.sub(r"(\d)\s?(?:m s|mps|kg|kilos?|kilograms?|metres?|meters?|hp|m)(?= |$)", r"\1", t)
    low = raw.lower()
    commands: list[dict] = []
    changes: list[dict] = []

    def module_number(mid: str, key: str, value: float, label: str, lo: float, hi: float) -> str | None:
        m = _module_cfg(spec, mid)
        if m is None:
            return "The %s module is not enabled in this game." % mid
        if not (lo <= value <= hi):
            return "%s must be between %s and %s." % (label, lo, hi)
        cfg = dict(m["config"])
        if cfg.get(key) == value:
            return "%s is already %s." % (label, value)
        changes.append({"label": label, "before": cfg.get(key), "after": value})
        cfg[key] = value
        commands.append({"command": "module.configure", "parameters": {"id": mid, "version": m["version"], "config": cfg}})
        return None

    def world_change(key: str, value, label: str) -> str | None:
        cfg = dict(spec["world"])
        if cfg[key] == value:
            return "%s is already %s." % (label, value)
        changes.append({"label": label, "before": cfg[key], "after": value})
        cfg[key] = value
        commands.append({"command": "world.configure", "parameters": cfg})
        return None

    def done(problem: str | None) -> dict:
        return {"refused": problem} if problem else {"commands": commands, "changes": changes}

    # A rename comes first: its title may hold any words ("rename the game to Darker Days" is not a lighting change).
    if (m := _RENAME.search(raw)) and _RENAME_START.search(raw):
        title = clean_text(m.group(1).strip().strip("\"'“”"), 100)
        if title is None:
            return done("Say the new title, 1 to 100 visible characters: rename the game to <title>")
        if title == spec["title"]:
            return done("The game is already called %s." % title)
        changes.append({"label": "Title", "before": spec["title"], "after": title})
        commands.append({"command": "game.describe", "parameters": {"title": title}})
        return done(None)
    if (m := re.search(r"(?:\bto|\bof|=)\s*(-?\d+),(\d+)(?![\d,])", low)) and not re.search(r"\b(?:move|add|place|put|spawn)\b", low):
        return done("Write decimals with a point: %s.%s, not %s,%s." % (m.group(1), m.group(2), m.group(1), m.group(2)))
    if _HOSTILE_COUNT.search(t):
        return {"refused": "Kiln Director can't add enemies or change how many there are yet. A game has the guards "
                           "its kind of game places (one on a 256 m map, two on a 512 m map), and only where combat is part of it."}
    if _HOSTILE_STAT.search(t) and not re.search(r"\b(?:move|delete|remove)\b.*\bto\s+-?\d", t):
        return {"refused": "Kiln Director can't change the sentry drone's speed, health or damage yet. It can move or delete "
                           "the drone, and change how much damage your own attacks do."}

    numeric = [
        (r"walk(?:ing)? speed (?:to |= ?|of )?" + _NUM, "movement", "walk_speed", "Walk speed (m/s)", 0.5, 12),
        (r"(?:sprint|run(?:ning)?) speed (?:to |= ?|of )?" + _NUM, "movement", "sprint_speed", "Sprint speed (m/s)", 0.5, 20),
        (r"jump height (?:to |= ?|of )?" + _NUM, "movement", "jump_height", "Jump height (m)", 0.1, 4),
        (r"(?:inventory )?capacity (?:to |= ?|of )?" + _NUM, "inventory", "capacity_kg", "Inventory capacity (kg)", 1, 500),
        (r"(?:max )?health (?:to |= ?|of )?" + _NUM, "attributes", "max_health", "Maximum health", 1, 10000),
        (r"(?:interaction |interact )?(?:range|reach) (?:to |= ?|of )?" + _NUM, "interaction", "range_m", "Interaction range (m)", 0.5, 5),
        (r"damage (?:to |= ?|of )?" + _NUM, "combat", "damage", "Attack damage", 0, 1000),
    ]
    for pattern, mid, key, label, lo, hi in numeric:
        m = re.search(pattern, t)
        if m:
            return done(module_number(mid, key, float(m.group(1)), label, lo, hi))
    for pattern, mid, key, label, lo, hi in _RELATIVE:
        m = re.search(pattern, t)
        if m:
            word = next(g for g in m.groups() if g)
            module = _module_cfg(spec, mid)
            if module is None:
                return done("The %s module is not enabled in this game." % mid)
            now = float(module["config"].get(key, MODULE_DEFAULTS.get(mid, {}).get(key, lo)))
            step = now * 1.25 if word in _UP_WORDS else now / 1.25
            value = min(hi, max(lo, round(step, 1)))
            return done(module_number(mid, key, value, label, lo, hi))
    world = spec["world"]
    m = re.search(r"(?:vegetation |tree )?density (?:to |= ?|of )?" + _NUM, t)
    if m:
        density = float(m.group(1))
        density = density / 100.0 if 1 < density <= 100 else density            # "80%" is 0.8
        if not (0 <= density <= 1):
            return done("Vegetation density must be between 0 and 1.")
        return done(world_change("vegetation_density", density, "Vegetation density"))
    if re.search(r"\b(more|denser|thicker|extra) (trees|vegetation|plants|forest|bushes)\b", t):
        return done(world_change("vegetation_density", round(min(1.0, world["vegetation_density"] + 0.2), 2), "Vegetation density"))
    if re.search(r"\b(fewer|less|sparser|thinner) (trees|vegetation|plants|forest|bushes)\b", t):
        return done(world_change("vegetation_density", round(max(0.0, world["vegetation_density"] - 0.2), 2), "Vegetation density"))
    if (m := re.search(r"elevation (?:to |= ?|of )?" + _NUM, t)):
        if not (0 <= float(m.group(1)) <= 100):
            return done("Elevation must be between 0 and 100 metres.")
        return done(world_change("elevation_m", float(m.group(1)), "Elevation (m)"))
    if re.search(r"\b(hillier|more hills|more mountains|steeper|more rugged)\b", t):
        return done(world_change("elevation_m", float(min(100, world["elevation_m"] + 8)), "Elevation (m)"))
    if re.search(r"\b(flatter|fewer hills|less hilly|less steep|smoother)\b", t):
        return done(world_change("elevation_m", float(max(0, world["elevation_m"] - 8)), "Elevation (m)"))
    if (m := re.search(r"seed (?:to |= ?)?(\d+)(?!\d)", t)):
        if len(m.group(1)) > 10 or int(m.group(1)) > 2147483647:
            return done("The seed must be at most 2147483647.")
        return done(world_change("seed", int(m.group(1)), "World seed"))
    if re.search(r"\b(new|different|another|reroll|randomi[sz]e) (seed|world|map|terrain|layout)\b", t):
        return done(world_change("seed", int(canonical_hash({"s": world["seed"], "r": spec["revision"]})[:7], 16), "World seed"))
    if (m := re.search(r"(?:world |map )?size (?:to |= ?|of )?" + _NUM, t)):
        if float(m.group(1)) not in WORLD_SIZES:
            return done("Worlds are 256 m or 512 m across. Try: set world size to 512")
        return done(world_change("size_m", int(float(m.group(1))), "World size (m)"))
    if re.search(r"\b(bigger|larger|huge|enlarge|expand)\b.*\b(world|map|island|area)\b|\b(world|map|island|area)\b.*\b(bigger|larger)\b", t):
        if world["size_m"] >= max(WORLD_SIZES):
            return done("The world is already 512 m across, the largest Kiln builds.")
        return done(world_change("size_m", 512, "World size (m)"))
    if re.search(r"\b(smaller|shrink|tinier)\b.*\b(world|map|island|area)\b|\b(world|map|island|area)\b.*\bsmaller\b", t):
        if world["size_m"] <= min(WORLD_SIZES):
            return done("The world is already 256 m across, the smallest Kiln builds.")
        return done(world_change("size_m", 256, "World size (m)"))
    if re.search(r"\b(darker|dimmer|gloomier|moodier)\b", t):
        at = _DARKER.index(world["lighting"])
        if at == len(_DARKER) - 1:
            return done("Dusk is the darkest lighting there is. Night isn't supported yet.")
        return done(world_change("lighting", _DARKER[at + 1], "Lighting"))
    if re.search(r"\b(brighter|lighter|sunnier)\b", t):
        at = _DARKER.index(world["lighting"])
        if at == 0:
            return done("Day is the brightest lighting there is.")
        return done(world_change("lighting", _DARKER[at - 1], "Lighting"))
    for value, terms in LIGHTING.items():
        # An edit names the light on purpose, so plain "day" counts here ("make it day").
        if re.search(r"\b(make|lighting|light|time of day|set|change|switch|turn)\b", t) and _find(t, terms + [value]):
            return done(world_change("lighting", value, "Lighting"))
    ids = {e["id"]: e for e in spec["entities"]}
    if (m := re.search(r"\bmove (.+?) to " + _NUM + r"[ ,]+" + _NUM, low)):
        entity_id, why = _entity_named(spec, m.group(1))
        if entity_id is None:
            return done(why)
        e = ids[entity_id]
        pos = [float(m.group(2)), e["position"][1], float(m.group(3))]
        changes.append({"label": "Position of %s (x, z)" % e["id"], "before": [e["position"][0], e["position"][2]], "after": [pos[0], pos[2]]})
        commands.append({"command": "entity.transform", "parameters": {"entity_id": e["id"], "position": pos,
                                                                       "rotation_deg": e["rotation_deg"], "scale": e["scale"]}})
        return done(None)
    if (m := re.search(r"\b(?:delete|remove|get rid of) ((?:the |a |an |that |this )?[a-z][a-z0-9_.-]*(?: [a-z]+)?)\s*$", low.strip(" .!"))):
        entity_id, why = _entity_named(spec, m.group(1))
        if entity_id is None:
            return done(why)
        changes.append({"label": "Entity %s" % entity_id, "before": "present", "after": "deleted"})
        commands.append({"command": "entity.delete", "parameters": {"entity_id": entity_id}})
        return done(None)
    if (m := re.search(r"\b(?:add|place|put|spawn) (?:a |an |one )?([a-z ]+?) at " + _NUM + r"[ ,]+" + _NUM, low)):
        wanted = m.group(1).strip()
        wanted = re.sub(r"^(?:new|another|more|big|small|large) ", "", wanted)
        placeable = {a: meta for a, meta in catalogue.assets().items() if {"prop", "building"} & set(meta["kinds"])}
        match = next((a for a, meta in placeable.items()                      # the asset's own name first, then its tags
                      if wanted == a.split(".")[1].replace("_", " ") or wanted == meta["record"]["name"].lower()), None) or \
            next((a for a, meta in placeable.items() if wanted in meta["record"]["name"].lower() or wanted in meta["tags"]), None)
        if match is None:
            names = sorted(a.split(".")[1].replace("_", " ") for a in placeable)
            return done("Nothing in the catalogue that can be placed matches '%s'. You can place: %s." % (wanted, ", ".join(names)))
        kind = "prop" if "prop" in placeable[match]["kinds"] else "building"
        n = 1
        while "%s_%02d" % (match.split(".")[1], n) in ids:
            n += 1
        new_id = "%s_%02d" % (match.split(".")[1], n)
        changes.append({"label": "New %s %s" % (kind, new_id), "before": None, "after": [float(m.group(2)), float(m.group(3))]})
        commands.append({"command": "entity.create", "parameters": {
            "id": new_id, "asset_id": match, "kind": kind, "position": [float(m.group(2)), 0, float(m.group(3))],
            "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}})
        return done(None)
    if (m := re.search(r"\b(enable|disable) (?:the )?([a-z]+)(?: module)?\b", t)):
        action, mid = m.group(1), m.group(2)
        reg = catalogue.module_registry()
        if mid not in reg["modules"]:
            return done("There is no module named %s." % mid)
        if action == "enable":
            if reg["support"][mid] == "planned":
                return done("This mechanic isn't supported yet: the %s module is planned." % mid)
            if _module_cfg(spec, mid):
                return done("The %s module is already enabled." % mid)
            changes.append({"label": "Module %s" % mid, "before": "disabled", "after": "enabled"})
            commands.append({"command": "module.enable", "parameters": {"id": mid, "version": "1.0.0", "config": MODULE_DEFAULTS.get(mid, {})}})
        else:
            if not _module_cfg(spec, mid):
                return done("The %s module is not enabled." % mid)
            changes.append({"label": "Module %s" % mid, "before": "enabled", "after": "disabled"})
            commands.append({"command": "module.disable", "parameters": {"id": mid}})
        return done(None)
    if re.search(r"\b(?:objective|objectives|goal|goals|quest|quests|mission)\b", t):
        return {"refused": "Kiln Director can't change objectives yet. They come from the kind of game. In Kiln Studio you can "
                           "move the things an objective points at."}
    if re.search(r"\b(?:harder|easier|more difficult|less difficult|tougher|more challenging)\b", t):
        return {"refused": "There is no single difficulty setting. These edits change how hard the game is:"}
    for terms, message in UNSUPPORTED:
        if _find(t, terms):
            return {"refused": message, "known": True}
    return {"refused": None}


def _suggestions(spec: dict, raw: str) -> list[str]:
    """The supported edits nearest to a request that was not understood, with this game's own numbers and ids."""
    t = _edit_words(raw)
    world = spec["world"]

    def has(pattern: str) -> bool:
        return re.search(r"\b(?:%s)" % pattern, t) is not None

    def module_value(mid: str, key: str, factor: float, digits: int = 1) -> float | None:
        m = _module_cfg(spec, mid)
        return None if m is None or key not in m["config"] else round(float(m["config"][key]) * factor, digits)
    out: list[str] = []
    hostile = next((e["id"] for e in spec["entities"] if _is_hostile(e)), None)
    if has("dark|night|light|bright|mood|gloom|sun|time|atmospher"):
        out += ["make it %s" % v for v in _DARKER if v != world["lighting"]]
    if has("fast|slow|speed|quick|sprint|run|walk"):
        for mid, key, label, factor in (("movement", "walk_speed", "walk speed", 1.25), ("movement", "sprint_speed", "sprint speed", 1.25)):
            value = module_value(mid, key, factor)
            if value is not None:
                out.append("set %s to %s" % (label, value))
    if has("hard|easy|easier|difficult|challeng|tough|danger|safe"):
        health = module_value("attributes", "max_health", 0.6, 0)
        if health is not None:
            out.append("set health to %d" % health)
        damage = module_value("combat", "damage", 0.75, 0)
        if damage is not None:
            out.append("set damage to %d" % damage)
        if hostile is None:
            out.append("set walk speed to %s" % (module_value("movement", "walk_speed", 0.85) or 4))
    if has("enem|drone|hostile|sentr|guard|monster|zombie|fight|combat"):
        if hostile is not None:
            out += ["delete %s" % hostile, "move %s to 20, 20" % hostile]
        damage = module_value("combat", "damage", 1.25, 0)
        if damage is not None:
            out.append("set damage to %d" % damage)
    if has("big|large|small|size|world|map|huge|tiny"):
        out.append("set world size to %d" % (256 if world["size_m"] == 512 else 512))
    if has("tree|forest|plant|vegetation|bush|grass|jungle"):
        out += ["more trees", "fewer trees"]
    if has("hill|mountain|flat|terrain|steep|valley"):
        out.append("set elevation to %d" % (4 if world["elevation_m"] >= 12 else 22))
    if has("add|place|put|spawn|crate|barrel|rock|props?\\b|objects?\\b"):
        out.append("add a crate at 10, 20")
    if has("jump"):
        value = module_value("movement", "jump_height", 1.25)
        if value is not None:
            out.append("set jump height to %s" % value)
    if has("health|life|lives|hp"):
        value = module_value("attributes", "max_health", 1.5, 0)
        if value is not None:
            out.append("set health to %d" % value)
    if has("name|title|call"):
        out.append("rename the game to <title>")
    seen: list[str] = []
    for s in out:
        if s not in seen:
            seen.append(s)
    return seen[:4]


def _apply_locally(spec: dict, command: dict) -> None:
    """Carry one proposed command into the working copy, so the next part of a compound request starts from it."""
    name, p = command["command"], command["parameters"]
    if name == "module.configure":
        for m in spec["modules"]:
            if m["id"] == p["id"]:
                m["config"] = dict(p["config"])
    elif name == "module.enable":
        spec["modules"].append({"id": p["id"], "version": p["version"], "config": dict(p["config"])})
    elif name == "module.disable":
        spec["modules"] = [m for m in spec["modules"] if m["id"] != p["id"]]
    elif name == "world.configure":
        spec["world"] = dict(p)
    elif name == "game.describe":
        spec.update({k: v for k, v in p.items()})
    elif name == "entity.delete":
        spec["entities"] = [e for e in spec["entities"] if e["id"] != p["entity_id"]]
    elif name == "entity.create":
        spec["entities"].append(dict(p))
    elif name == "entity.transform":
        for e in spec["entities"]:
            if e["id"] == p["entity_id"]:
                e.update(position=p["position"], rotation_deg=p["rotation_deg"], scale=p["scale"])


def propose_edit(spec: dict, text: str) -> dict:
    """Translate an instruction into typed authoring commands. Never applies anything.

    A request may hold several changes joined by "and", "then" or commas. Every part that is understood becomes a
    command; every part that is not is listed under `skipped` with the reason, so nothing is dropped without a
    word. A request that is not understood at all gets `suggestions`: the nearest supported edits for this game.
    """
    import copy
    raw = text.strip()[:500]
    work = copy.deepcopy(spec)
    commands: list[dict] = []
    changes: list[dict] = []
    skipped: list[dict] = []
    parts = _split_request(raw)
    for part in parts:
        result = _edit_one(work, part)
        if "commands" in result:
            for command in result["commands"]:
                # Two changes to the same module or to the world become one command with both changes in it.
                same = next((c for c in commands if c["command"] == command["command"] and command["command"] in ("module.configure", "world.configure")
                             and (command["command"] == "world.configure" or c["parameters"]["id"] == command["parameters"]["id"])), None)
                if same is not None:
                    same["parameters"] = command["parameters"]
                else:
                    commands.append(command)
                _apply_locally(work, command)
            changes += result["changes"]
        else:
            skipped.append({"text": part, "message": result["refused"] or "This part wasn't understood.",
                            "suggestions": [] if result.get("known") else _suggestions(spec, part)})
    if not commands:
        first = skipped[0] if skipped else {"message": None, "suggestions": []}
        understood_refusal = len(skipped) == 1 and first["message"] != "This part wasn't understood."
        suggestions = _suggestions(spec, raw)
        return {"status": "unsupported", "provider": PROVIDER, "supported": SUPPORTED_EDITS, "suggestions": suggestions,
                "message": first["message"] if understood_refusal else
                ("Kiln Director didn't understand that. It follows a fixed list of edit commands%s"
                 % (". These are the closest ones for this game:" if suggestions else ".")),
                "note": "Kiln Director matches a fixed list of commands. It is not a chat assistant and does not use AI."}
    destructive = any(c["command"] in ("entity.delete", "module.disable") for c in commands) or \
        any(c["command"] == "world.configure" and (c["parameters"]["seed"] != spec["world"]["seed"]
                                                   or c["parameters"]["size_m"] != spec["world"]["size_m"]
                                                   or c["parameters"]["biome"] != spec["world"]["biome"]) for c in commands)
    regenerates = destructive and any(c["command"] == "world.configure" for c in commands)
    return {"status": "proposal", "provider": PROVIDER, "commands": commands, "changes": changes, "skipped": skipped,
            "summary": "; ".join("%s: %s -> %s" % (c["label"], c["before"], c["after"]) for c in changes),
            "requires_approval": True, "destructive": destructive,
            "note": "Regenerates the whole world layout." if regenerates else ""}
