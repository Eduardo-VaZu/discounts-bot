from src.persistency.models import Topic
from src.use_cases.products import percent_off
from src.use_cases.products.sync_products import ScrapedProduct


def topic_takes(topic: Topic, product: ScrapedProduct) -> bool:
    """Whether the product is an offer of this topic: its whole discount, the one the bot
    shows, is in the topic's range, and its category holds one of the topic's words."""
    if not topic.min_percent <= percent_off(product.list_price, product.price) <= topic.max_percent:
        return False
    category = product.category.lower()
    return not topic.categories or any(word.lower() in category for word in topic.categories)
