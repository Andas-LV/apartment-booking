"""WebSocket: статус брони приходит без polling. Источник — Redis Pub/Sub."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.errors import Unauthorized
from app.core.security import decode_token

router = APIRouter()


@router.websocket("/ws/bookings")
async def booking_updates(websocket: WebSocket):
    container = websocket.app.state.container
    await websocket.accept()
    try:
        first = await websocket.receive_json()  # токен первым сообщением, а не в URL (не в логах)
        payload = decode_token(container.settings, first.get("token", ""), "access")
    except (Unauthorized, ValueError, WebSocketDisconnect):
        await websocket.close(code=4401)
        return
    pubsub = container.redis.pubsub()
    await pubsub.subscribe(f"user:{payload['sub']}")
    try:
        await websocket.send_json({"type": "ready"})
        async for message in pubsub.listen():
            if message["type"] == "message":
                await websocket.send_text(message["data"])
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await pubsub.aclose()
