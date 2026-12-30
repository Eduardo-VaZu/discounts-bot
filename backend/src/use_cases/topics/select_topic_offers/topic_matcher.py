import re
from decimal import Decimal

from src.persistency.models import Topic
from src.shared import fold
from src.use_cases.products import percent_off
from src.use_cases.products.sync_products import ScrapedProduct

# Third-party sellers list license keys (Windows, Office) at 70% off in this category.
SOFTWARE = "software"
# The same keys are filed under drives, accessories or cameras too. Only the words of a license
# itself: "Windows" or "Office" alone would also hide laptops and desks, and "con licencia" or
# "de licencia" says a toy or a school bag is a licensed brand.
LICENSE_NAME = re.compile(r"\bantivirus\b|(?<!con )(?<!de )\blicencias?\b", re.IGNORECASE)

# Third-party sellers list these at half of a price they never had, and they fill the top of a
# topic. By category and not by name, since a serum with vitamin C is a real offer; the few for
# pets stay.
SUPPLEMENTS = re.compile(r"^(?!mascotas/).*/(?:vitaminas|suplement)")

# Soles an offer must save: a candy at half price is a big percentage of nothing. Low on purpose,
# since most of the groceries save under S/ 10.
MIN_SAVING = Decimal(3)


def topic_takes(topic: Topic, product: ScrapedProduct) -> bool:
    """Whether the product is an offer of this topic: its whole discount, the one the bot
    shows, and its price are in the topic's ranges, it saves more than cents, and its category
    holds one of the topic's words. Software licenses, whatever category their seller filed them
    under, and supplements are in no topic."""
    if product.list_price - product.price < MIN_SAVING:
        return False
    if not topic.min_percent <= percent_off(product.list_price, product.price) <= topic.max_percent:
        return False
    if product.price <= topic.above_price:
        return False
    if topic.max_price is not None and product.price > topic.max_price:
        return False
    category = fold(product.category)
    if category.rsplit("/", 1)[-1].strip() == SOFTWARE or LICENSE_NAME.search(product.name):
        return False
    if SUPPLEMENTS.match(category):
        return False
    return not topic.categories or any(word_matches(w, category) for w in topic.categories)


def word_matches(word: str, category: str) -> bool:
    """`category` comes folded. A word that ends in a slash is a whole department, the first part
    of the path, with something after it or alone; any other is looked for anywhere."""
    word = fold(word)
    return f"{category}/".startswith(word) if word.endswith("/") else word in category
