import asyncio
import json
import logging
from collections import defaultdict

from fastapi import WebSocket

from .config import settings

try:
    import redis.asyncio as redis_async
except ImportError:  # Permite ejecutar pruebas locales sin Redis instalado.
    redis_async = None


logger = logging.getLogger("puebla_ride.realtime")
CHANNEL = "puebla_ride:realtime"


class ConnectionManager:
    def __init__(self):
        self.connections: dict[int, set[WebSocket]] = defaultdict(set)
        self.redis = None
        self.pubsub = None
        self.listener_task: asyncio.Task | None = None

    async def start(self):
        if not settings.redis_url or redis_async is None:
            return
        try:
            self.redis = redis_async.from_url(settings.redis_url, decode_responses=True)
            await self.redis.ping()
            self.pubsub = self.redis.pubsub()
            await self.pubsub.subscribe(CHANNEL)
            self.listener_task = asyncio.create_task(self._listen())
            logger.info("Redis pub/sub habilitado para WebSockets")
        except Exception:
            logger.exception("Redis no disponible; WebSockets funcionarán sólo dentro de esta instancia")
            await self._close_redis()

    async def stop(self):
        if self.listener_task:
            self.listener_task.cancel()
            try:
                await self.listener_task
            except asyncio.CancelledError:
                pass
            self.listener_task = None
        await self._close_redis()

    async def _close_redis(self):
        if self.pubsub:
            try:
                await self.pubsub.close()
            except Exception:
                pass
            self.pubsub = None
        if self.redis:
            try:
                await self.redis.aclose()
            except Exception:
                pass
            self.redis = None

    async def _listen(self):
        try:
            async for message in self.pubsub.listen():
                if message.get("type") != "message":
                    continue
                try:
                    envelope = json.loads(message["data"])
                    await self._send_local(int(envelope["user_id"]), envelope["payload"])
                except Exception:
                    logger.exception("Evento Redis inválido")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Se perdió el listener Redis")

    async def connect(self, user_id: int, websocket: WebSocket):
        await websocket.accept()
        self.connections[user_id].add(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket):
        sockets = self.connections.get(user_id)
        if not sockets:
            return
        sockets.discard(websocket)
        if not sockets:
            self.connections.pop(user_id, None)

    async def _send_local(self, user_id: int, payload: dict):
        stale = []
        for websocket in list(self.connections.get(user_id, set())):
            try:
                await websocket.send_json(payload)
            except Exception:
                stale.append(websocket)
        for websocket in stale:
            self.disconnect(user_id, websocket)

    async def send_user(self, user_id: int, payload: dict):
        if self.redis:
            try:
                await self.redis.publish(CHANNEL, json.dumps({"user_id": user_id, "payload": payload}))
                return
            except Exception:
                logger.exception("No fue posible publicar en Redis; usando entrega local")
        await self._send_local(user_id, payload)


manager = ConnectionManager()
