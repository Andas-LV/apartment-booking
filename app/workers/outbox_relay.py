"""Переносит события из таблицы outbox в брокер."""

from app.db.base import utcnow
from app.repositories.outbox import OutboxRepository


async def relay_once(container) -> int:
    async with container.db.session() as session, session.begin():
        events = await OutboxRepository(session).unsent()
        for event in events:
            await container.broker.publish(
                event.topic, event.key, {"event_id": event.event_id, **event.payload}
            )
            event.sent_at = utcnow()  # ORM заметит изменение и сделает UPDATE при commit
    return len(events)
