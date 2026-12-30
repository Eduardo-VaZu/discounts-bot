from src.persistency.models import Topic
from src.use_cases.topics.topic_contract import TopicContract


def to_topic_contract(topic: Topic) -> TopicContract:
    return TopicContract(
        chat_id=topic.chat_id,
        thread_id=topic.thread_id,
        name=topic.name,
        min_percent=topic.min_percent,
        max_percent=topic.max_percent,
        above_price=topic.above_price,
        max_price=topic.max_price,
        categories=list(topic.categories),
        enabled=topic.enabled,
    )
