#!/usr/bin/env python3
"""Convert busuu_dialogues_<lang>.json (from busuu_export_dialogues.js) into an Anki deck.

Usage:
    pip install genanki
    python busuu_dialogues_to_anki.py   # newest busuu_dialogues_*.json in this folder -> busuu_dialogues.apkg
    python busuu_dialogues_to_anki.py busuu_dialogues_ja.json -o busuu_dialogues_ja.apkg
    python busuu_dialogues_to_anki.py busuu_dialogues_ja.json --no-audio   # skip MP3 download

One note per dialogue line, with two cards:
  * Reading   - Japanese (kanji form, key phrase highlighted) -> English + audio
  * Listening - audio only -> Japanese + English
Each card shows the previous line as context, and the back shows the whole
dialogue so you can see where the line sits. Suspend whichever card type you
don't want in the browser (Card type: Listening).

Note GUIDs are derived from the activity ID + line index, so re-importing
after finishing more lessons adds the new ones and updates the rest.
"""
import argparse
import glob
import html
import os
import re
import sys
import urllib.request

import genanki

MODEL_ID = 1733000003
DECK_ID = 1733000011

CSS = """
.card { font-family: "Hiragino Sans", "Noto Sans JP", sans-serif; font-size: 20px;
        text-align: center; max-width: 680px; margin: auto; }
.meta { font-size: 13px; color: #888; }
.ctx { font-size: 15px; color: #888; margin: 10px 0; }
.speaker { font-size: 14px; color: #6a8; }
.jp { font-size: 30px; margin: 8px 0; }
.kana { font-size: 18px; color: #666; }
.en { font-size: 20px; margin: 8px 0; }
.key { color: #e67e22; font-weight: bold; }
.dialogue { text-align: left; font-size: 15px; margin-top: 16px; border-top: 1px solid #ccc; }
.dialogue .cur { background: rgba(230,126,34,.15); }
.dialogue p { margin: 4px 0; }
"""

FIELDS = ["Japanese", "Kana", "English", "Audio", "Speaker", "Context",
          "Dialogue", "Intro", "Lesson", "Level", "BusuuID"]

META = '<div class="meta">{{Level}} · {{Lesson}}</div>'
CTX = '{{#Context}}<div class="ctx">{{Context}}</div>{{/Context}}'
BACK = ('<div class="speaker">{{Speaker}}</div><div class="jp">{{Japanese}}</div>'
        '{{#Kana}}<div class="kana">{{Kana}}</div>{{/Kana}}'
        '<div class="en">{{English}}</div>{{Audio}}'
        '<div class="dialogue"><p class="meta">{{Intro}}</p>{{Dialogue}}</div>')

MODEL = genanki.Model(
    MODEL_ID,
    "Busuu Dialogue Line",
    fields=[{"name": f} for f in FIELDS],
    templates=[
        {
            "name": "Reading",
            "qfmt": META + CTX + '<div class="speaker">{{Speaker}}</div>'
                    '<div class="jp">{{Japanese}}</div>',
            "afmt": META + CTX + '<hr id="answer">' + BACK,
        },
        {
            "name": "Listening",
            "qfmt": '{{#Audio}}' + META + CTX + '<div class="speaker">{{Speaker}}</div>'
                    '{{Audio}}<div class="meta">(listen)</div>{{/Audio}}',
            "afmt": META + CTX + '<hr id="answer">' + BACK,
        },
    ],
    css=CSS,
)


def fmt(s: str) -> str:
    """Escape, then turn Busuu's [k]...[/k] key-phrase markers into a highlight."""
    s = html.escape((s or "").strip(), quote=False)
    return re.sub(r"\[k\](.*?)\[/k\]", r'<span class="key">\1</span>', s)


def plain(s: str) -> str:
    return re.sub(r"\[/?k\]", "", s or "").strip()


def fetch_audio(url: str, cache: str):
    if not url:
        return None
    name = "busuu_" + re.sub(r"[^\w.\-]", "_", url.rsplit("/", 1)[-1])
    path = os.path.join(cache, name)
    if not os.path.exists(path):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r, open(path, "wb") as f:
                f.write(r.read())
        except Exception as e:  # keep going; card just has no audio
            print(f"  audio failed: {url} ({e})", file=sys.stderr)
            return None
    return path


def tagify(s):
    return re.sub(r"[^\w\-]+", "_", s or "").strip("_")[:60]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json_file", nargs="?", help="default: newest busuu_dialogues_*.json here",
                    default=max(glob.glob("busuu_dialogues_*.json"), key=os.path.getmtime, default=None))
    ap.add_argument("-o", "--out", default="busuu_dialogues.apkg")
    ap.add_argument("--deck", default="Busuu::Japanese::Dialogues")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--audio-cache", default="busuu_media")
    a = ap.parse_args()
    if not a.json_file:
        ap.error("no busuu_dialogues_*.json in this folder; run busuu_export_dialogues.js first")

    import json
    with open(a.json_file, encoding="utf-8") as f:
        dialogues = json.load(f)

    if not a.no_audio:
        os.makedirs(a.audio_cache, exist_ok=True)

    deck = genanki.Deck(DECK_ID, a.deck)
    media, n = [], 0
    for d in dialogues:
        lines = d.get("lines", [])
        lesson = (d.get("lesson") or "").strip() or plain(d.get("intro", ""))[:60]
        level = (d.get("level") or "").strip()
        tags = ["busuu", "busuu::dialogue", f"level::{level or 'NA'}"]
        if d.get("lesson"):
            tags.append(f"busuu::lesson::{tagify(d['lesson'])}")

        jp_of = [l.get("kanji") or l.get("kana") or "" for l in lines]
        for i, l in enumerate(lines):
            jp = jp_of[i]
            kana = l.get("kana", "")
            audio_field = ""
            if not a.no_audio:
                p = fetch_audio(l.get("audio", ""), a.audio_cache)
                if p:
                    media.append(p)
                    audio_field = f"[sound:{os.path.basename(p)}]"

            context = ""
            if i > 0:
                prev = lines[i - 1]
                context = f'{html.escape(prev.get("speaker", ""))}: {fmt(jp_of[i - 1])}'
            transcript = "".join(
                f'<p{" class=cur" if j == i else ""}><b>{html.escape(x.get("speaker", ""))}</b>: '
                f'{fmt(jp_of[j])} <span class="meta">{html.escape(plain(x.get("en", "")))}</span></p>'
                for j, x in enumerate(lines))

            note_id = f'{d["id"]}#{i}'
            deck.add_note(genanki.Note(
                model=MODEL,
                fields=[
                    fmt(jp),
                    fmt(kana) if plain(kana) != plain(jp) else "",  # only if it adds reading info
                    fmt(l.get("en", "")),
                    audio_field,
                    html.escape(l.get("speaker", "")),
                    context,
                    transcript,
                    html.escape(plain(d.get("intro", ""))),
                    html.escape(lesson),
                    html.escape(level),
                    note_id,
                ],
                guid=genanki.guid_for(note_id),
                tags=tags,
            ))
            n += 1

    pkg = genanki.Package(deck)
    pkg.media_files = sorted(set(media))
    pkg.write_to_file(a.out)
    print(f"Wrote {a.out} from {a.json_file}: {len(dialogues)} dialogues, {n} line notes, "
          f"{len(set(media))} audio files", file=sys.stderr)


if __name__ == "__main__":
    main()
