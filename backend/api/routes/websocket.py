"""
backend/api/routes/websocket.py
=================================
WHAT:  WebSocket endpoint for real-time telemetry streaming.

       WS /ws/telemetry

WHY:   Allows the frontend dashboard and external consumers to receive live
       telemetry updates, application-level heartbeats, and telemetry
       freshness/staleness status without polling the REST API repeatedly.

FEATURES:
       - Multi-client connection tracking (in-memory, no DB writes)
       - Safe cleanup of disconnected and inactive clients
       - Application-level ping/pong and configurable server heartbeats
       - Distinct tracking of WebSocket connectivity vs. device telemetry freshness
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from backend.utils.logger import get_logger
from config.settings import settings

logger = get_logger(__name__)
router = APIRouter(tags=["WebSocket"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Connection manager
# ---------------------------------------------------------------------------
class ConnectionManager:
    """Manages active WebSocket connections and telemetry freshness state."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []
        self.client_info: dict[WebSocket, dict[str, Any]] = {}
        self.last_telemetry_at: Optional[datetime] = None
        self.last_equipment_id: Optional[str] = None
        self.last_device_id: Optional[str] = None
        self.by_source = {}
        self.last_source: Optional[str] = None

    async def connect(self, websocket: WebSocket, source_filter: Optional[str] = None) -> str:
        """Accept a new WebSocket connection and register its metadata."""
        await websocket.accept()
        now = _utcnow()
        client_id = f"ws-{uuid.uuid4().hex[:8]}"
        if websocket not in self.active_connections:
            self.active_connections.append(websocket)
        self.client_info[websocket] = {
            "client_id": client_id,
            "connected_at": now,
            "last_seen": now,
            "source_filter": source_filter,
        }
        logger.info(
            "WebSocket client %s connected. Active connections: %d",
            client_id,
            len(self.active_connections),
        )
        return client_id

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket from the active pool and metadata registry."""
        info = self.client_info.pop(websocket, None)
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        client_id = info["client_id"] if info else "unknown"
        logger.info(
            "WebSocket client %s disconnected. Active connections: %d",
            client_id,
            len(self.active_connections),
        )

    def touch_client(self, websocket: WebSocket, now: Optional[datetime] = None) -> None:
        """Update last_seen timestamp when a client sends a message."""
        if websocket in self.client_info:
            self.client_info[websocket]["last_seen"] = now or _utcnow()

    def record_telemetry(
        self,
        telemetry_data: dict[str, Any],
        now: Optional[datetime] = None,
    ) -> None:
        """Record latest telemetry arrival metadata (in-memory only)."""
        self.last_telemetry_at = now or _utcnow()
        self.last_equipment_id = telemetry_data.get("equipment_id")
        self.last_device_id = telemetry_data.get("device_id")
        self.last_source = telemetry_data.get("source")
        if self.last_source in ("hardware", "simulator"):
            self.by_source[self.last_source] = (self.last_telemetry_at, self.last_equipment_id, self.last_device_id)

    def get_telemetry_freshness(self, now: Optional[datetime] = None, source=None) -> dict[str, Any]:
        """Distinguish WebSocket connectivity from actual device telemetry freshness."""
        ref_now = now or _utcnow()
        last, equipment, device = (self.by_source.get(source, (None,None,None)) if source else
                                   (self.last_telemetry_at,self.last_equipment_id,self.last_device_id))
        if last is None:
            telemetry_state = "NO_DATA"
            seconds_since = None
        else:
            seconds_since = round((ref_now - last).total_seconds(), 2)
            if seconds_since <= settings.WS_TELEMETRY_STALE_SECONDS:
                telemetry_state = "LIVE"
            elif seconds_since <= settings.WS_INACTIVE_TIMEOUT_SECONDS:
                telemetry_state = "STALE"
            else:
                telemetry_state = "DISCONNECTED"

        return {
            "ws_connected": len(self.active_connections) > 0,
            "active_clients": len(self.active_connections),
            "telemetry_state": telemetry_state,
            "is_stale": telemetry_state in ("STALE", "DISCONNECTED"),
            "last_telemetry_at": (
                last.isoformat() if last else None
            ),
            "seconds_since_telemetry": seconds_since,
            "equipment_id": equipment,
            "device_id": device,
            "source": source or self.last_source,
        }

    async def cleanup_inactive_clients(self, now: Optional[datetime] = None) -> int:
        """Disconnect clients that have been inactive beyond WS_INACTIVE_TIMEOUT_SECONDS."""
        ref_now = now or _utcnow()
        timeout = settings.WS_INACTIVE_TIMEOUT_SECONDS
        stale_clients = [
            ws
            for ws, meta in list(self.client_info.items())
            if (ref_now - meta["last_seen"]).total_seconds() > timeout
        ]
        for ws in stale_clients:
            try:
                await ws.close(code=1001, reason="Inactive WebSocket client")
            except Exception:
                pass
            self.disconnect(ws)
        return len(stale_clients)

    def set_client_source(self, websocket: WebSocket, source_filter: Optional[str]) -> None:
        """Update the server-side source filter ('hardware', 'simulator', or None) for a client."""
        if websocket in self.client_info:
            self.client_info[websocket]["source_filter"] = source_filter

    async def broadcast(self, message: dict[str, Any], source: Optional[str] = None) -> None:
        """Send a JSON message to matching connected clients, cleaning up broken ones."""
        disconnected: list[WebSocket] = []
        for connection in list(self.active_connections):
            from backend.security import operator
            if isinstance(connection, WebSocket) and not operator(connection):
                disconnected.append(connection)
                try:
                    await asyncio.wait_for(connection.close(code=1008), 3)
                except Exception:
                    logger.warning("Expired socket close failed")
                continue
            client_filter = self.client_info.get(connection, {}).get("source_filter")
            if source and client_filter and client_filter != source:
                continue
            try:
                await asyncio.wait_for(connection.send_json(message), 3)
            except Exception:
                disconnected.append(connection)

        for ws in disconnected:
            self.disconnect(ws)


# Shared singleton — imported by telemetry route to call broadcast
manager = ConnectionManager()


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------
@router.websocket("/ws/telemetry")
async def websocket_telemetry(
    websocket: WebSocket,
    source: Optional[str] = Query(default=None),
) -> None:
    """WebSocket endpoint for real-time telemetry streaming, heartbeats, and freshness."""
    from backend.security import operator
    if not operator(websocket):
        await websocket.close(code=1008)
        return
    norm_source = source.strip().lower() if source else None
    if norm_source not in (None, "hardware", "simulator"):
        await websocket.close(code=1008, reason="Invalid source filter")
        return

    client_id = await manager.connect(websocket, source_filter=norm_source)
    try:
        freshness = manager.get_telemetry_freshness(source=norm_source)
        await websocket.send_json({
            "type":             "connected",
            "client_id":        client_id,
            "message":          "GridGuard AI WebSocket — real-time telemetry stream",
            "timestamp":        _utcnow().isoformat(),
            "telemetry_status": freshness,
        })

        while operator(websocket):
            try:
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=settings.WS_HEARTBEAT_INTERVAL_SECONDS,
                )
                manager.touch_client(websocket)
                try:
                    msg = json.loads(data)
                    if msg.get("type") == "ping":
                        await websocket.send_json({
                            "type":             "pong",
                            "timestamp":        _utcnow().isoformat(),
                            "telemetry_status": manager.get_telemetry_freshness(source=norm_source),
                        })
                    elif msg.get("type") == "subscribe":
                        req_src = msg.get("source")
                        if req_src in (None, "hardware", "simulator"):
                            norm_source = req_src
                            manager.set_client_source(websocket, req_src)
                            await websocket.send_json({
                                "type": "subscribed",
                                "source": req_src,
                                "timestamp": _utcnow().isoformat(),
                            })
                except Exception:
                    pass  # Ignore malformed messages
            except asyncio.TimeoutError:
                # Application-level heartbeat + telemetry freshness check
                await manager.cleanup_inactive_clients()
                if websocket not in manager.client_info:
                    break
                freshness = manager.get_telemetry_freshness(source=norm_source)
                await websocket.send_json({
                    "type":             "heartbeat",
                    "timestamp":        _utcnow().isoformat(),
                    "telemetry_status": freshness,
                })
                if freshness["is_stale"]:
                    await websocket.send_json({
                        "type":      "telemetry_status",
                        "timestamp": _utcnow().isoformat(),
                        **freshness,
                    })
            except WebSocketDisconnect:
                break

        if websocket in manager.client_info:
            await websocket.close(code=1008)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)


# ---------------------------------------------------------------------------
# Broadcast helper — called from POST /api/telemetry
# ---------------------------------------------------------------------------
async def broadcast_telemetry(telemetry_data: dict[str, Any]) -> None:
    """Broadcast a new telemetry reading to all WebSocket clients."""
    manager.record_telemetry(telemetry_data)
    if not manager.active_connections:
        return  # No clients — skip network send

    message = {
        "type":      "telemetry",
        "timestamp": _utcnow().isoformat(),
        "data":      telemetry_data,
    }
    await manager.broadcast(message, source=telemetry_data.get("source"))
    logger.debug("Broadcast telemetry to %d clients", len(manager.active_connections))


async def broadcast_alert_event(event_type: str, alert_data: dict[str, Any]) -> None:
    """Broadcast an alert lifecycle event (acknowledged/resolved) to all WebSocket clients."""
    if not manager.active_connections:
        return

    message = {
        "type":      "alert_event",
        "event":     event_type,
        "timestamp": _utcnow().isoformat(),
        "data":      alert_data,
    }
    await manager.broadcast(message, source=alert_data.get("source", "unknown"))
    logger.debug("Broadcast alert_event (%s) to %d clients", event_type, len(manager.active_connections))
