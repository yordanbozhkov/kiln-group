"""Reading a typed description: words, plurals, close misspellings, negation, and what was left unread.

This is word matching, not understanding. It exists so that the keyword interpreter (director.py) is honest about
its limits: a word after "no" is not a request, "factories" is "factory", "forrest" is shown as read as "forest",
and words that changed nothing are listed instead of being dropped without a word. Nothing here calls a model.
"""
from __future__ import annotations

import re

BOUNDARY = "|"          # stands for punctuation that ends a clause; a phrase or a "no ..." never reaches across it
NEGATORS = frozenset("no not without never none nothing zero dont don doesnt doesn isnt isn arent aren cannot cant nor neither minus".split())
_SKIPPED_AFTER_NEGATOR = frozenset("a an the any of more other t be is are have has got real kind sort too very overly "
                                   "really".split())
NEGATION_REACH = 3      # how many words after "no" / "not" / "without" are taken as negated
# Words that end what "no" covers: "no enemies in the forest" rules out enemies, not the forest; "no enemies and a
# beach" asks for a beach. "or" / "nor" carry the negation on ("no enemies or traps").
NEGATION_STOPS = frozenset("and in on at with near by through under over inside across around from to into onto during "
                           "for while where when which that then so but plus beside along among behind past".split())
MAX_UNRECOGNISED = 12

# Everyday words that carry no setting. They are never reported as "not used". The list is deliberately broad: a
# word missing from it is reported, which is the honest side to err on.
FUNCTION_WORDS = frozenset("""
a about above across after again against all almost alone along already also although always am among an and another any
anyone anything anywhere are around as at away back be because been before behind being below beside best better between
both but by came can come comes could did do does doing done down during each either else end enough even ever every
everyone everything few first for from get gets getting give given go goes going gone good got great had has have having
he her here hers him his how however i if in inside instead into is it its itself just keep kind know last least less
let lets like likes little long look looks lot lots made make makes making many may maybe me might mine more most much
must my myself near need needs new next nice now of off often oh ok okay old on once one ones only onto or other others
our out outside over own part people perhaps place places please put quite rather really right said same say see seem
should since so some someone something sometimes somewhere soon still such sure take takes than thank thanks that the
their them then there these they thing things think this those though through till to today together too toward towards
try trying two three four five six seven eight nine ten under until up upon us use used uses using very want wants was way
we well went were what whatever when where whether which while who whole whose why will with within would yes yet you your
yours yourself
""".split())
# Words about games in general. They change nothing and are not reported on their own, but after "no" they are
# ("no trees", "no fences"): the builder ruled something out and should hear that it was not acted on.
FILLER = frozenset("""
game games play playing player players world worlds map maps level levels place area areas land lands scene scenes mode
set setting settings style type types thing idea ideas project version simple easy fun cool awesome amazing nice pretty
beautiful lovely interesting relaxing chill start starts starting begin begins end ends ending finish win wins winning
goal goals objective objectives task tasks mission missions find finds finding found collect collects collecting collected
pick picking grab grabbing take get reach reaches reaching go walk walks walking run runs running jump jumps jumping move
moves moving look looking stand standing wander wandering travel travelling around across between somewhere everywhere
item items thing stuff object objects resource resources material materials tool tools kit kits part parts piece pieces
component components wood stone stones rock rocks fibre fiber metal scrap card cards key keys tower exit point clearing
quest quests day days tree trees bush bushes grass water hill ground path paths building buildings wall walls fence crate crates barrel barrels
want wanted would like love need make made build built create created creating design designed add added adding put
have has with without lots many few some several plenty full empty big bigger biggest little tiny huge
first-person first person single-player singleplayer offline solo alone pc windows keyboard mouse
called named name title about based inspired theme themed feel feeling vibe vibes mood atmosphere time times minute
minutes hour hours short quick long final main little bit kinda sorta basically really actually maybe probably
old abandoned deserted lost hidden secret mysterious quiet lonely empty wild remote distant
""".split())
STOP = FUNCTION_WORDS | FILLER

# Real English words that sit one letter away from a term and must not be read as that term.
NOT_CLOSE = frozenset("explode explodes exploded savage savages inland factor factors starch blight father rather lather "
                      "single singles planet planets dessert desserts hanger diving forget forgot former signed gathered "
                      "survey surveys".split())


def tokens(text: str) -> list[str]:
    """Lower-case words (letters, digits, hyphens), with BOUNDARY where punctuation ends a clause. Apostrophes are
    dropped inside a word, so "don't" is "dont"."""
    lowered = text.lower().replace("’", "'")
    lowered = re.sub(r"(?<=[a-z])'(?=[a-z])", "", lowered)
    out: list[str] = []
    for piece in re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*|[,.;:!?()\n]+|\bbut\b", lowered):
        if re.fullmatch(r"[,.;:!?()\n]+", piece) or piece == "but":
            if out and out[-1] != BOUNDARY:
                out.append(BOUNDARY)
        elif glued := re.fullmatch(r"(\d+(?:\.\d+)?)([a-z]+)", piece):
            out += [glued.group(1), glued.group(2)]       # "2km" is "2 km", "512m" is "512 m"
        else:
            out.append(piece)
    return out


def is_plural_of(token: str, word: str) -> bool:
    """Whether `token` is the plural of `word` ("factories" of "factory", "boxes" of "box", "drones" of "drone")."""
    if len(word) < 3 or token == word:
        return False
    if word.endswith("y") and len(word) > 3 and word[-2] not in "aeiou":
        return token == word[:-1] + "ies"
    if word.endswith(("s", "x", "z", "ch", "sh")):
        return token == word + "es"
    return token == word + "s"


def _close(token: str, word: str) -> bool:
    """One slip apart: a letter missing, extra, wrong or swapped with its neighbour. Only for words of six letters
    or more that start with the same letter, so short everyday words are never bent into a setting."""
    if len(word) < 6 or len(token) < 6 or token[0] != word[0] or abs(len(token) - len(word)) > 1 or token == word:
        return False
    if len(token) == len(word):
        diff = [i for i in range(len(word)) if token[i] != word[i]]
        if len(diff) == 1:
            return True
        return len(diff) == 2 and diff[1] == diff[0] + 1 and token[diff[0]] == word[diff[1]] and token[diff[1]] == word[diff[0]]
    longer, shorter = (token, word) if len(token) > len(word) else (word, token)
    for i in range(len(longer)):
        if longer[:i] + longer[i + 1:] == shorter:
            return True
    return False


class Reading:
    """One description, read word by word. Every match marks the words it used, so what is left can be reported."""

    def __init__(self, text: str, vocabulary: set[str] | None = None):
        self.raw = text
        self.tokens = tokens(text[:2000])
        self.used = [False] * len(self.tokens)
        self.vocabulary = vocabulary or set()          # every single word any table knows: never bent into another
        self._negated_at = self._negation()

    def _negation(self) -> list[bool]:
        negated = [False] * len(self.tokens)
        for i, tok in enumerate(self.tokens):
            if tok not in NEGATORS:
                continue
            self.used[i] = True
            reach, j = NEGATION_REACH, i + 1
            while j < len(self.tokens) and reach > 0 and self.tokens[j] != BOUNDARY:
                if self.tokens[j] in NEGATORS:
                    break
                if self.tokens[j] in NEGATION_STOPS:
                    if reach < NEGATION_REACH:      # something was ruled out already: "no enemies in the forest"
                        break
                    j += 1                          # nothing yet: "not in a forest", "nothing to fight"
                    continue
                negated[j] = True
                if self.tokens[j] not in _SKIPPED_AFTER_NEGATOR and self.tokens[j] not in ("or", "nor"):
                    reach -= 1
                # The first word a table knows is what was ruled out: "not too big forest" keeps the forest. "or"
                # carries on to the next one ("no enemies or drones").
                if self._known(self.tokens[j]) and (j + 1 >= len(self.tokens) or self.tokens[j + 1] not in ("or", "nor")):
                    break
                j += 1
        return negated

    def _known(self, token: str) -> bool:
        if token in FUNCTION_WORDS or token in _SKIPPED_AFTER_NEGATOR:     # "a" is in "build a base", but says nothing
            return False
        return any(w in self.vocabulary for w in (token, token[:-1], token[:-2], token[:-3] + "y") if w)

    def _word_matches(self, token: str, word: str, close: bool) -> str | None:
        if token == word:
            return "exact"
        if is_plural_of(token, word):
            return "exact"
        if close and token not in self.vocabulary and token not in STOP and token not in NOT_CLOSE and _close(token, word):
            return "close"
        return None

    def matches(self, terms: list[str], close: bool = False) -> list[dict]:
        """Every place one of `terms` occurs, in text order: {term, written, start, negated, close}."""
        found: list[dict] = []
        for term in terms:
            words = term.split(" ")
            for start in range(len(self.tokens) - len(words) + 1):
                kinds = [self._word_matches(self.tokens[start + k], w, close and len(words) == 1) for k, w in enumerate(words)]
                if any(k is None for k in kinds):
                    continue
                found.append({"term": term, "written": " ".join(self.tokens[start:start + len(words)]), "start": start,
                              "length": len(words), "negated": any(self._negated_at[start:start + len(words)]),
                              "close": "close" in kinds})
        found.sort(key=lambda m: (m["start"], m["close"]))
        for m in found:
            for k in range(m["start"], m["start"] + m["length"]):
                self.used[k] = True
        return found

    def find(self, terms: list[str], close: bool = False) -> dict | None:
        """The first place one of `terms` is asked for (not after "no"). Exact matches come before close ones."""
        hits = [m for m in self.matches(terms, close) if not m["negated"]]
        exact = [m for m in hits if not m["close"]]
        return (exact or hits or [None])[0]

    def refused(self, terms: list[str]) -> dict | None:
        """The first place one of `terms` is ruled out ("no enemies", "not a forest")."""
        return next((m for m in self.matches(terms) if m["negated"]), None)

    def numbers(self) -> list[dict]:
        """Numbers followed by a word ("50 enemies", "2 km"): {value, unit, written}."""
        out = []
        for i, tok in enumerate(self.tokens[:-1]):
            if re.fullmatch(r"\d+(?:\.\d+)?", tok) and self.tokens[i + 1] != BOUNDARY and not self.tokens[i + 1][0].isdigit():
                out.append({"value": float(tok), "unit": self.tokens[i + 1], "written": "%s %s" % (tok, self.tokens[i + 1]), "start": i})
        return out

    def mark(self, start: int, length: int = 1) -> None:
        for k in range(start, min(start + length, len(self.used))):
            self.used[k] = True

    def unrecognised(self) -> list[str]:
        """Words that matched nothing and are not everyday words, in the order written, each once."""
        out: list[str] = []
        for i, tok in enumerate(self.tokens):
            if self.used[i] or tok == BOUNDARY or len(tok) < 3 or tok[0].isdigit():
                continue
            if self._negated_at[i] and tok not in FUNCTION_WORDS and tok not in _SKIPPED_AFTER_NEGATOR:
                phrase = "no " + tok                # ruled out, and nothing acted on it
                if phrase not in out:
                    out.append(phrase)
                continue
            if tok in STOP or tok in self.vocabulary:
                continue
            if any(is_plural_of(tok, s) for s in (tok[:-1], tok[:-2], tok[:-3] + "y") if s in STOP or s in self.vocabulary):
                continue
            if tok not in out:
                out.append(tok)
        return out[:MAX_UNRECOGNISED]

    def language(self) -> str:
        """"english", or "other" when the text is mostly non-Latin letters or almost none of its words are known."""
        letters = [ch for ch in self.raw if ch.isalpha()]
        if letters and sum(1 for ch in letters if ord(ch) > 0x24F) / len(letters) > 0.3:
            return "other"
        words = [t for t in self.tokens if t != BOUNDARY and not t[0].isdigit()]
        if len(words) >= 4:
            known = sum(1 for i, t in enumerate(self.tokens) if t != BOUNDARY and (t in STOP or t in self.vocabulary or self.used[i]))
            if known / len(words) < 0.25:
                return "other"
        return "english"
