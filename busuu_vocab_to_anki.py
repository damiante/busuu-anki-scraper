#!/usr/bin/env python3
"""Convert busuu_vocab_<lang>.json (from busuu_export_vocab.js) into an Anki deck.

Usage:
    pip install genanki
    python busuu_vocab_to_anki.py   # newest busuu_vocab_*.json in this folder -> busuu_vocab.apkg
    python busuu_vocab_to_anki.py busuu_vocab_ja.json -o busuu_vocab_ja.apkg
    python busuu_vocab_to_anki.py busuu_vocab_ja.json --no-media   # skip audio/image download

One note per word, with two cards:
  * Recognition - Japanese -> English (+ word/example audio, image)
  * Production  - English (+ image) -> Japanese
Suspend whichever card type you don't want in the browser.

Busuu writes each word as "kana / kanji / romaji" in no fixed order; the
script splits that into Word (kanji form if there is one), Reading (kana)
and Romaji. Notes are tagged busuu::strength::weak|medium|strong from your
Busuu word strength, and GUIDs come from Busuu's entity IDs, so re-importing
updates existing notes (keeping your review history) and adds new words.
"""
import argparse
import glob
import html
import json
import os
import re
import sys
import urllib.request

import genanki

MODEL_ID = 1733000004
DECK_ID = 1733000012

JP = re.compile(r"[぀-ヿ㐀-鿿々〆ヶ]")
KANJI = re.compile(r"[㐀-鿿々〆ヶ]")

CSS = """
.card { font-family: "Hiragino Sans", "Noto Sans JP", sans-serif; font-size: 20px;
        text-align: center; max-width: 640px; margin: auto; }
.word { font-size: 40px; margin: 10px 0; }
.reading { font-size: 20px; color: #666; }
.romaji { font-size: 14px; color: #999; }
.en { font-size: 24px; margin: 10px 0; }
.example { margin-top: 16px; font-size: 18px; }
.example .ex-en { color: #666; font-size: 16px; }
img { max-width: 260px; max-height: 200px; border-radius: 8px; }
.meta { font-size: 12px; color: #aaa; }
"""

FIELDS = ["Word", "Reading", "Romaji", "English", "Audio", "Image",
          "Example", "ExampleKana", "ExampleEnglish", "ExampleAudio", "BusuuID"]

JP_SIDE = ('<div class="word">{{Word}}</div>'
           '{{#Reading}}<div class="reading">{{Reading}}</div>{{/Reading}}')
JP_DETAIL = ('{{#Romaji}}<div class="romaji">{{Romaji}}</div>{{/Romaji}}{{Audio}}')
EXAMPLE = ('{{#Example}}<div class="example"><div>{{Example}} {{ExampleAudio}}</div>'
           '{{#ExampleKana}}<div class="reading">{{ExampleKana}}</div>{{/ExampleKana}}'
           '<div class="ex-en">{{ExampleEnglish}}</div></div>{{/Example}}')

MODEL = genanki.Model(
    MODEL_ID,
    "Busuu Vocab",
    fields=[{"name": f} for f in FIELDS],
    templates=[
        {
            "name": "Recognition",
            "qfmt": JP_SIDE,
            "afmt": JP_SIDE + JP_DETAIL + '<hr id="answer"><div class="en">{{English}}</div>'
                    '<div>{{Image}}</div>' + EXAMPLE,
        },
        {
            "name": "Production",
            "qfmt": '<div class="en">{{English}}</div><div>{{Image}}</div>',
            "afmt": '<div class="en">{{English}}</div><hr id="answer">' + JP_SIDE + JP_DETAIL
                    + EXAMPLE,
        },
    ],
    css=CSS,
)

STRENGTH = {0: "weak", 1: "weak", 2: "medium", 3: "medium", 4: "strong"}


def split_phrase(phrase: str, kanji_hint: str = ""):
    """'あう / 会う / au' -> ('会う', 'あう', 'au'). Order varies on Busuu's side."""
    parts = [p.strip() for p in (phrase or "").split("/") if p.strip()]
    jp = [p for p in parts if JP.search(p)]
    romaji = " / ".join(p for p in parts if not JP.search(p))
    with_kanji = [p for p in jp if KANJI.search(p)]
    kana_only = [p for p in jp if not KANJI.search(p)]
    kanji_hint = (kanji_hint or "").strip()
    if kanji_hint and kanji_hint not in with_kanji:
        with_kanji.insert(0, kanji_hint)
    if with_kanji:
        return " / ".join(with_kanji), " / ".join(kana_only), romaji
    return " / ".join(kana_only), "", romaji


def esc(s):
    return html.escape((s or "").strip(), quote=False)


def fetch(url: str, cache: str):
    if not url:
        return None
    name = "busuu_" + re.sub(r"[^\w.\-]", "_", url.rsplit("/", 1)[-1].split("?")[0])
    path = os.path.join(cache, name)
    if not os.path.exists(path):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r, open(path, "wb") as f:
                f.write(r.read())
        except Exception as e:  # keep going; the card just lacks that media
            print(f"  media failed: {url} ({e})", file=sys.stderr)
            return None
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json_file", nargs="?", help="default: newest busuu_vocab_*.json here",
                    default=max(glob.glob("busuu_vocab_*.json"), key=os.path.getmtime, default=None))
    ap.add_argument("-o", "--out", default="busuu_vocab.apkg")
    ap.add_argument("--deck", default="Busuu::Japanese::Vocabulary")
    ap.add_argument("--no-media", action="store_true", help="don't download audio/images")
    ap.add_argument("--no-images", action="store_true", help="download audio but not images")
    ap.add_argument("--media-cache", default="busuu_media")
    a = ap.parse_args()
    if not a.json_file:
        ap.error("no busuu_vocab_*.json in this folder; run busuu_export_vocab.js first")

    with open(a.json_file, encoding="utf-8") as f:
        words = json.load(f)
    if not a.no_media:
        os.makedirs(a.media_cache, exist_ok=True)

    deck = genanki.Deck(DECK_ID, a.deck)
    media, seen, counts = set(), set(), {"weak": 0, "medium": 0, "strong": 0}

    def media_field(url, kind):
        if a.no_media or (kind == "img" and a.no_images):
            return ""
        p = fetch(url, a.media_cache)
        if not p:
            return ""
        media.add(p)
        name = os.path.basename(p)
        return f'<img src="{name}">' if kind == "img" else f"[sound:{name}]"

    for w in words:
        if w["id"] in seen or not w.get("phrase") or not w.get("en"):
            continue
        seen.add(w["id"])
        word, reading, romaji = split_phrase(w["phrase"], w.get("phrase_kanji", ""))
        ex_kanji, ex_kana = w.get("example_kanji", ""), w.get("example_kana", "")
        example = ex_kanji or ex_kana
        strength = STRENGTH.get(w.get("strength"), "weak")
        counts[strength] += 1
        tags = ["busuu", "busuu::vocab", f"busuu::strength::{strength}"]
        if w.get("saved"):
            tags.append("busuu::favourite")

        deck.add_note(genanki.Note(
            model=MODEL,
            fields=[
                esc(word), esc(reading), esc(romaji), esc(w["en"]),
                media_field(w.get("audio"), "audio"),
                media_field(w.get("image"), "img"),
                esc(example),
                esc(ex_kana) if ex_kana and ex_kana != example else "",
                esc(w.get("example_en")),
                media_field(w.get("example_audio"), "audio") if example else "",
                w["id"],
            ],
            guid=genanki.guid_for(w["id"]),
            tags=tags,
        ))

    pkg = genanki.Package(deck)
    pkg.media_files = sorted(media)
    pkg.write_to_file(a.out)
    print(f"Wrote {a.out} from {a.json_file}: {len(seen)} words "
          f"({counts['weak']} weak, {counts['medium']} medium, {counts['strong']} strong), "
          f"{len(media)} media files", file=sys.stderr)


if __name__ == "__main__":
    main()
