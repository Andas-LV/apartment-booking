from sqlalchemy import select

from app.models import OutboxEvent
from app.repositories.base import BaseRepository


class OutboxRepository(BaseRepository[OutboxEvent]):
    model = OutboxEvent

    def emit(self, topic: str, key: str, payload: dict) -> None:
        self.session.add(OutboxEvent(topic=topic, key=key, payload=payload))

    async def unsent(self, limit: int = 100) -> list[OutboxEvent]:
        rows = await self.session.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.sent_at.is_(None))
            .order_by(OutboxEvent.id)
            .limit(limit)
            .with_for_update(skip_locked=True)  # несколько воркеров не возьмут одно и то же
        )
        return list(rows)
