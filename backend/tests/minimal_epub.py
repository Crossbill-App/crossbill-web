"""The fixture book ``tests/fixtures/minimal.epub``: xpoints in it with their text and
CSS selectors, xpoints it lacks, and a copy of it that is not well-formed.
"""

from tests.conftest import MINIMAL_EPUB
from tests.epub_builders import with_member

# An HTML-style <br> in chapter two: ebooklib and the Readium parser read past it,
# and the Character Offset library refuses the book.
NOT_WELL_FORMED_EPUB = with_member(
    MINIMAL_EPUB, "OEBPS/chapter2.xhtml", lambda content: content.replace(b"</h1>", b"<br></h1>")
)

# The second of the two identical paragraphs of chapter one: #intro's children
# are h1, p, p, p, p, so it is nth-child(4) rather than nth-child(2).
PLACEABLE_TEXT = "The lantern went out at midnight"
PLACEABLE_START = "/body/DocFragment[1]/body/div/p[3]/text().0"
PLACEABLE_END = "/body/DocFragment[1]/body/div/p[3]/text().32"
PLACEABLE_SELECTOR = "#intro > p:nth-child(4)"

UNPLACEABLE_TEXT = "A passage of a chapter this book does not have"
UNPLACEABLE_START = "/body/DocFragment[9]/body/div/p[1]/text().0"
UNPLACEABLE_END = "/body/DocFragment[9]/body/div/p[1]/text().5"

# The starts of the two chapters' headings.
CH1_START = "/body/DocFragment[1]/body/div/h1/text().0"
CH2_START = "/body/DocFragment[2]/body/div/h1/text().0"

# The start of chapter two's first paragraph, at offset 193.
CH2_P1 = "/body/DocFragment[2]/body/div/p[1]/text().0"
CH2_P1_SELECTOR = "#second > p:nth-child(2)"
CH2_P1_END = "/body/DocFragment[2]/body/div/p[1]/text().32"

# The starts of chapter one's first and fourth paragraphs, at offsets 11 and 136.
CH1_P1 = "/body/DocFragment[1]/body/div/p[1]/text().0"
CH1_P4 = "/body/DocFragment[1]/body/div/p[4]/text().0"
CH1_P4_END = "/body/DocFragment[1]/body/div/p[4]/text().31"
CH1_P4_SELECTOR = "#intro > p:nth-child(5)"

# From chapter one's last paragraph into chapter two: offsets 136 to 225, and no
# single Locator, since a Locator addresses one document.
ACROSS_DOCUMENTS_TEXT = "Nothing else in the house moved until morning. Chapter Two Morning"
