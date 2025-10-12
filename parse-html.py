#!/usr/bin/python3

from html.parser import HTMLParser
import html
import re


INPUT_FILE = "./vocab-page.html"
OUTPUT_FILE = "./cards.txt"  # Anki likes plaintext even if the format is csv


def remove_romaji(text):
    """
    Remove romaji (romanized Japanese) from vocab text.

    Romaji appears in patterns like:
    - "dekiru / できる" -> "できる"
    - "あう / 会う / au" -> "あう / 会う"
    - "あさごはん / 朝ご飯/ asagohan" -> "あさごはん / 朝ご飯"
    - "あたらしい / atarashii / 新しい" -> "あたらしい / 新しい"

    Strategy: Remove any slash-separated segment that contains only ASCII letters,
    spaces, periods, and common punctuation (romaji characters).
    """
    if not text:
        return text

    # Split by forward slash
    parts = text.split('/')

    # Keep only parts that contain Japanese characters (hiragana, katakana, or kanji)
    # or are very short ASCII (like "N/A" or single letters used in Japanese context)
    japanese_parts = []

    for part in parts:
        part_stripped = part.strip()
        if not part_stripped:
            continue

        # Check if this part contains any Japanese characters
        # Hiragana: \u3040-\u309F
        # Katakana: \u30A0-\u30FF
        # Kanji: \u4E00-\u9FFF
        has_japanese = bool(re.search(r'[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]', part_stripped))

        if has_japanese:
            japanese_parts.append(part_stripped)

    # Join the remaining parts
    result = ' / '.join(japanese_parts) if japanese_parts else text
    return result.strip()


class Card:
    """Represents a single flashcard with Japanese/English vocab and optional examples."""

    def __init__(self, jp_vocab="", en_vocab="", jp_example="", en_example=""):
        self.jp_vocab = jp_vocab.strip()
        self.en_vocab = en_vocab.strip()
        self.jp_example = jp_example.strip()
        self.en_example = en_example.strip()

    def __repr__(self):
        return f"<Card: {self.jp_vocab} / {self.en_vocab}>"

    def __eq__(self, other):
        """Enable deduplication by comparing card content."""
        if not isinstance(other, Card):
            return False
        return (self.jp_vocab == other.jp_vocab and
                self.en_vocab == other.en_vocab and
                self.jp_example == other.jp_example and
                self.en_example == other.en_example)

    def __hash__(self):
        """Enable using cards in sets for deduplication."""
        return hash((self.jp_vocab, self.en_vocab, self.jp_example, self.en_example))

    def get_sort_key(self):
        """Return a key for consistent sorting (vocab first, then examples)."""
        return (self.jp_vocab, self.en_vocab, self.jp_example, self.en_example)

    def is_valid(self):
        """Check if card has minimum required data."""
        return bool(self.jp_vocab and self.en_vocab)

    def export(self):
        """Export card in Anki CSV format."""
        if not self.is_valid():
            return ""

        # Build Japanese side: always vocab, optionally add example
        jp_side = self.jp_vocab
        if self.jp_example:
            jp_side += "<br>" + self.jp_example

        # Build English side: always vocab, optionally add example
        en_side = self.en_vocab
        if self.en_example:
            en_side += "<br>" + self.en_example

        # CSV format: front,back
        # Escape any commas in the content by quoting if needed
        if ',' in jp_side or '"' in jp_side:
            jp_side = '"' + jp_side.replace('"', '""') + '"'
        if ',' in en_side or '"' in en_side:
            en_side = '"' + en_side.replace('"', '""') + '"'

        return f"{jp_side},{en_side}\n"


class VocabPageParser(HTMLParser):
    """Parser to extract vocabulary cards from Busuu HTML page."""

    def __init__(self):
        super().__init__()
        self.cards = []
        self.current_card = None

        # State tracking for what kind of data we're expecting next
        self.expecting_jp_vocab = False
        self.expecting_en_vocab = False
        self.expecting_jp_example = False
        self.expecting_en_example = False

        # Accumulator for text data (handles multi-part text nodes)
        self.current_text = []

    def handle_starttag(self, tag, attrs):
        """Process opening HTML tags to identify vocab elements."""
        if tag != "div":
            return

        # Convert attrs to dict for easier lookup
        attr_dict = dict(attrs)
        class_name = attr_dict.get("class", "")

        # Check for the four vocab element types
        if class_name == "vocab-list-row__course-language":
            # Japanese vocab signals start of new card
            self._save_current_card()
            self.current_card = Card()
            self.expecting_jp_vocab = True
            self.current_text = []

        elif class_name == "vocab-list-row__interface-language":
            # English vocab
            self.expecting_en_vocab = True
            self.current_text = []

        elif class_name == "vocab-list-row__keyphrase-course":
            # Japanese example
            self.expecting_jp_example = True
            self.current_text = []

        elif class_name == "vocab-list-row__keyphrase-interface":
            # English example
            self.expecting_en_example = True
            self.current_text = []

    def handle_data(self, data):
        """Collect text data from HTML."""
        # Accumulate text if we're expecting any vocab element
        if any([self.expecting_jp_vocab, self.expecting_en_vocab,
                self.expecting_jp_example, self.expecting_en_example]):
            # Decode HTML entities and accumulate
            decoded = html.unescape(data)
            self.current_text.append(decoded)

    def handle_endtag(self, tag):
        """Process closing tags to finalize text collection."""
        if tag != "div":
            return

        # When div closes, save accumulated text to current card
        if self.current_card is not None:
            text = ''.join(self.current_text).strip()

            if self.expecting_jp_vocab and text:
                self.current_card.jp_vocab = remove_romaji(text)
                self.expecting_jp_vocab = False
                self.current_text = []

            elif self.expecting_en_vocab and text:
                self.current_card.en_vocab = text
                self.expecting_en_vocab = False
                self.current_text = []

            elif self.expecting_jp_example and text:
                self.current_card.jp_example = text
                self.expecting_jp_example = False
                self.current_text = []

            elif self.expecting_en_example and text:
                self.current_card.en_example = text
                self.expecting_en_example = False
                self.current_text = []

    def _save_current_card(self):
        """Save current card if it's valid."""
        if self.current_card is not None and self.current_card.is_valid():
            self.cards.append(self.current_card)

    def get_cards(self):
        """Finalize parsing and return all collected cards."""
        # Save the last card
        self._save_current_card()
        return self.cards


def main():
    """Parse HTML file and generate Anki deck."""
    print(f"Reading vocabulary from {INPUT_FILE}...")

    parser = VocabPageParser()

    # Read and parse entire file
    with open(INPUT_FILE, "r", encoding="utf-8") as in_f:
        content = in_f.read()
        parser.feed(content)

    # Get all cards
    all_cards = parser.get_cards()
    print(f"Parsed {len(all_cards)} total vocab items")

    # Deduplicate while preserving order
    seen = set()
    unique_cards = []
    for card in all_cards:
        if card not in seen:
            seen.add(card)
            unique_cards.append(card)

    if len(all_cards) != len(unique_cards):
        print(f"Removed {len(all_cards) - len(unique_cards)} duplicates")

    # Sort cards for consistent ordering (critical for Anki import tracking)
    # This ensures the same HTML always generates the same card order
    sorted_cards = sorted(unique_cards, key=lambda c: c.get_sort_key())

    # Count cards with/without examples
    with_examples = sum(1 for c in sorted_cards if c.jp_example and c.en_example)
    without_examples = len(sorted_cards) - with_examples

    print(f"Final deck: {len(sorted_cards)} unique cards")
    print(f"  - {with_examples} with example sentences")
    print(f"  - {without_examples} without examples")

    # Export to file
    with open(OUTPUT_FILE, "w", encoding="utf-8") as out_f:
        for card in sorted_cards:
            out_f.write(card.export())

    print(f"Exported to {OUTPUT_FILE}")
    print("Ready to import into Anki!")


if __name__ == "__main__":
    main()