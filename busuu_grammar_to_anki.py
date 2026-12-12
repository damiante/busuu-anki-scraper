#!/usr/bin/env python3
"""Convert a Busuu grammar_review JSON export into an Anki deck (.apkg).

Usage:
    pip install genanki
    python busuu_grammar_to_anki.py   # newest busuu_grammar_*.json in this folder -> busuu_grammar.apkg
    python busuu_grammar_to_anki.py busuu_grammar_ja.json -o busuu_grammar_ja.apkg

Produces two note types:
  * Busuu Grammar   - one note per explanation screen (tip / tip_table)
  * Busuu Sentence  - one note per example sentence parsed from the tips
                      ("Romaji / Japanese (English)" format), JP -> EN
Note GUIDs derive from Busuu's exercise IDs, so re-importing updates notes
instead of duplicating them (and keeps your review history).
"""
import argparse
import glob
import html
import json
import os
import re
import sys

import genanki

LANG_OUT = "en"

# Stable IDs so re-imports map onto the same model/deck.
GRAMMAR_MODEL_ID = 1733000001
SENTENCE_MODEL_ID = 1733000002
DECK_ID = 1733000010

CSS = """
.card { font-family: "Hiragino Sans", "Noto Sans JP", sans-serif; font-size: 20px;
        text-align: left; max-width: 640px; margin: auto; }
.meta { font-size: 13px; color: #888; }
.title { font-size: 24px; font-weight: bold; margin: 8px 0; }
.examples li { margin: 6px 0; }
table { border-collapse: collapse; } td { border: 1px solid #ccc; padding: 6px; }
.jp { font-size: 28px; }
"""

GRAMMAR_MODEL = genanki.Model(
    GRAMMAR_MODEL_ID,
    "Busuu Grammar",
    fields=[{"name": n} for n in
            ("Title", "Topic", "Category", "Level", "Explanation", "Examples", "BusuuID")],
    templates=[{
        "name": "Explain",
        "qfmt": '<div class="meta">{{Category}} · {{Level}}</div>'
                '<div class="title">{{Topic}}</div><div>{{Title}}</div>',
        "afmt": '{{FrontSide}}<hr id="answer">{{Explanation}}'
                '<div class="examples">{{Examples}}</div>',
    }],
    css=CSS,
)

SENTENCE_MODEL = genanki.Model(
    SENTENCE_MODEL_ID,
    "Busuu Sentence",
    fields=[{"name": n} for n in
            ("Japanese", "Romaji", "English", "Topic", "Extra", "BusuuID")],
    templates=[{
        "name": "JP->EN",
        "qfmt": '<div class="meta">{{Topic}}</div><div class="jp">{{Japanese}}</div>',
        "afmt": '{{FrontSide}}<hr id="answer"><div>{{Romaji}}</div>'
                '<div><b>{{English}}</b></div><div>{{Extra}}</div>',
    }],
    css=CSS,
)

ALLOWED_TAGS = re.compile(r"</?(?!(?:b|u|i|br)\b)[a-z][^>]*>", re.I)


def clean(s: str) -> str:
    """Keep simple formatting tags only."""
    s = ALLOWED_TAGS.sub("", s or "").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", s).strip()


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


class Resolver:
    def __init__(self, tmap):
        self.tmap = tmap

    def __call__(self, v):
        if isinstance(v, str) and v in self.tmap:
            return self.tmap[v].get(LANG_OUT, {}).get("value", "")
        if isinstance(v, list):
            return [self(x) for x in v]
        if isinstance(v, dict):
            return {k: self(x) for k, x in v.items()}
        return v


def render_examples(ex_type, examples):
    if ex_type == "tip_table" and isinstance(examples, dict):
        rows = []
        for r in sorted(examples, key=int):
            cells = examples[r]
            rows.append("<tr>" + "".join(
                f"<td>{clean(cells[c])}</td>" for c in sorted(cells, key=int)) + "</tr>")
        return "<table>" + "".join(rows) + "</table>"
    if isinstance(examples, list) and examples:
        return "<ul>" + "".join(f"<li>{clean(e)}</li>" for e in examples) + "</ul>"
    return ""


JP_CHAR = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
LATIN = re.compile(r"[A-Za-z]")


def top_level_groups(s):
    """Yield (start, end, inner) for each top-level (...) / （...） group."""
    depth, start = 0, None
    for i, ch in enumerate(s):
        if ch in "(（":
            if depth == 0:
                start = i
            depth += 1
        elif ch in ")）" and depth:
            depth -= 1
            if depth == 0:
                yield start, i + 1, s[start + 1:i]


def parse_sentence(example: str):
    """Parse Busuu's assorted example formats into jp / romaji / en / extra, e.g.
      'Watashi wa Emi desu. / わたしはえみです。(I'm Emi.)'
      'わたしはそばをたべます。(Watashi wa soba o tabemasu.) - I eat soba.'
      'いつおきますか。(When will you get up?)'
      '私は友だちと…。/わたしはともだちと…。(I eat udon with a friend.) note'
    The first top-level paren group containing Latin text splits the line.
    Before it: '/'-separated parts, Japanese ones -> jp, Latin ones -> romaji.
    If Latin text follows the group, the group is romaji and the tail is English;
    otherwise the group is English and any tail is kept as a note."""
    first, *rest = re.split(r"<br\s*/?>", example, maxsplit=1)
    plain = first.strip()
    g = next((g for g in top_level_groups(plain)
              if LATIN.search(strip_tags(g[2]))), None)
    if not g:
        return None
    pre, inner, post = plain[:g[0]], g[2].strip(), plain[g[1]:].strip()
    parts = [p.strip() for p in re.split(r"(?<!<)/", pre) if p.strip()]
    jp = " / ".join(p for p in parts if JP_CHAR.search(strip_tags(p)))
    romaji = " / ".join(p for p in parts if not JP_CHAR.search(strip_tags(p)))
    dashed = bool(re.match(r"^[-–:]", post))
    post_clean = re.sub(r"^[-–:]\s*", "", post)
    extra = [rest[0]] if rest else []
    # Tail is the English (so the group is romaji) if it's introduced by a dash
    # or starts straight away with Latin text; anything else (e.g. '⚠️ NOT…') is a note.
    tail_is_en = (post_clean and not JP_CHAR.search(strip_tags(post_clean))
                  and (dashed or LATIN.match(strip_tags(post_clean))))
    if tail_is_en and not romaji:
        romaji, en = inner, post_clean
    else:
        en = inner
        if post_clean:
            extra.insert(0, post_clean)
    if not jp or not en:
        return None
    return {"jp": clean(jp), "romaji": clean(romaji), "en": clean(en),
            "extra": clean("<br>".join(extra))}


def tagify(s):
    return re.sub(r"[^\w\-]+", "_", strip_tags(s)).strip("_")[:60]


def build(data, deck_name):
    T = Resolver(data.get("translation_map", {}))
    deck = genanki.Deck(DECK_ID, deck_name)
    n_g = n_s = 0
    for cat in data.get("grammar_categories", []):
        cat_name = strip_tags(T(cat["content"].get("name")))
        for topic in cat.get("grammar_topics", []):
            tc = topic.get("content", {})
            topic_name = strip_tags(T(tc.get("name")))
            level = (tc.get("level") or "").upper()
            tags = ["busuu", f"busuu::{tagify(cat_name)}", f"level::{level or 'NA'}"]
            for ex in topic.get("structure") or []:
                if ex.get("type") not in ("tip", "tip_table"):
                    continue
                c = T(ex.get("content", {}))
                title = clean(c.get("title") or c.get("instructions") or "")
                deck.add_note(genanki.Note(
                    model=GRAMMAR_MODEL,
                    fields=[title, topic_name, cat_name, level, clean(c.get("text")),
                            render_examples(ex["type"], c.get("examples")), ex["id"]],
                    guid=genanki.guid_for(ex["id"]),
                    tags=tags,
                ))
                n_g += 1
                if ex["type"] == "tip":
                    for i, e in enumerate(c.get("examples") or []):
                        s = parse_sentence(e)
                        if not s:
                            continue
                        sid = f"{ex['id']}#{i}"
                        deck.add_note(genanki.Note(
                            model=SENTENCE_MODEL,
                            fields=[s["jp"], s["romaji"], s["en"], topic_name,
                                    s["extra"], sid],
                            guid=genanki.guid_for(sid),
                            tags=tags + ["busuu::sentence"],
                        ))
                        n_s += 1
    return deck, n_g, n_s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json_file", nargs="?", help="default: newest busuu_grammar_*.json here",
                    default=max(glob.glob("busuu_grammar_*.json"), key=os.path.getmtime, default=None))
    ap.add_argument("-o", "--out", default="busuu_grammar.apkg")
    ap.add_argument("--deck", default="Busuu::Japanese::Grammar")
    a = ap.parse_args()
    if not a.json_file:
        ap.error("no busuu_grammar_*.json in this folder; run busuu_export_grammar.js first")
    with open(a.json_file, encoding="utf-8") as f:
        data = json.load(f)
    deck, n_g, n_s = build(data, a.deck)
    genanki.Package(deck).write_to_file(a.out)
    print(f"Wrote {a.out} from {a.json_file}: {n_g} grammar notes, {n_s} sentence notes", file=sys.stderr)


if __name__ == "__main__":
    main()
