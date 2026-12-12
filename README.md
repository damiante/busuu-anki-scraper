# busuu-anki-scraper

Turn your Busuu Japanese course content into Anki decks: vocabulary, grammar explanations and lesson dialogues.

Busuu's web app loads everything as JSON from `api.busuu.com`, so there's no HTML parsing. Each content type has two pieces:

1. **An export snippet** (`busuu_export_*.js`) that you paste into the browser DevTools console on busuu.com while logged in. It calls the same API the site uses, with your session cookies, and downloads a JSON file.
2. **A converter** (`busuu_*_to_anki.py`) that turns that JSON into an `.apkg` you import into Anki.

```bash
pip install genanki
```

| Content | Export snippet | Output JSON | Converter |
|---|---|---|---|
| Vocabulary (Review → Vocabulary) | `busuu_export_vocab.js` | `busuu_vocab_ja.json` | `busuu_vocab_to_anki.py` |
| Grammar (Review → Grammar) | `busuu_export_grammar.js` | `busuu_grammar_ja.json` | `busuu_grammar_to_anki.py` |
| Lesson dialogues (completed lessons) | `busuu_export_dialogues.js` | `busuu_dialogues_ja.json` | `busuu_dialogues_to_anki.py` |

Put the exported JSON files in this folder, then build every deck at once:

```bash
python busuu_all_to_anki.py
```

Or build one:

```bash
python busuu_vocab_to_anki.py       # -> busuu_vocab.apkg
python busuu_grammar_to_anki.py     # -> busuu_grammar.apkg
python busuu_dialogues_to_anki.py   # -> busuu_dialogues.apkg
```

Each converter finds its input by filename (`busuu_vocab_*.json` and so on) in the current folder. If several match, such as a browser's `busuu_vocab_ja (1).json`, it uses the newest. To choose files yourself, pass a path and `-o`, e.g. `python busuu_vocab_to_anki.py busuu_vocab_ja.json -o my_vocab.apkg`.

Audio and images download from Busuu's CDN into `busuu_media/` (cached between runs) and are bundled into the deck. Use `--no-media` (vocab) or `--no-audio` (dialogues) to skip that.

## Decks and card types

All decks sit under `Busuu::Japanese::…`. Each converter has its own note type.

- **Busuu Vocab**: one note per word. *Recognition* (JP → EN) and *Production* (EN + image → JP) cards. Fields: kanji form, kana reading, romaji, English, word audio, image, example sentence (kanji and kana), its English and audio. Tagged `busuu::strength::weak|medium|strong` from your Busuu word strength, plus `busuu::favourite`.
- **Busuu Grammar**: one note per explanation screen. The front is the topic and screen title; the back is the explanation with its examples or table. Tagged by category and CEFR level.
- **Busuu Sentence**: JP → EN cards for the example sentences parsed out of the grammar screens.
- **Busuu Dialogue Line**: one note per dialogue line. *Reading* (JP → EN) and *Listening* (audio → text) cards, with the previous line as context and the full dialogue on the back. Busuu's key phrase in each line is highlighted.

If you don't want a card type, suspend it in the Anki browser (e.g. search `card:Listening`).

## Re-importing

Note GUIDs come from Busuu's own IDs, not from card order. Re-running an export and re-importing updates existing notes, keeps your review history, and adds anything new, such as newly learnt words or newly completed dialogues.

## Notes

- The dialogue export only includes lessons you've completed. It doesn't fetch content you haven't unlocked.
- Busuu stores the kanji spelling of sentences in a field called `phonetic`, and the kana spelling in `value`.
- To use another course language, change `LANG` at the top of each snippet. The converters' Japanese-specific parsing (kana/kanji/romaji splitting, CSS fonts) would need adjusting.
