import asyncio
import logging
from typing import Optional
import websockets
import gaze

logger = logging.getLogger(__name__)

HOST = "localhost"
PORT = 8765

# Connected extension clients
_clients: set = set()

# Shared reference to the latest webcam frame (set by main.py)
latest_frame = None

# Queue for outbound messages (main.py puts "pause"/"play" here)
broadcast_queue: asyncio.Queue = asyncio.Queue()


async def broadcast(message: str) -> None:
    """Send a message to all connected extension clients."""
    await broadcast_queue.put(message)


async def _broadcaster() -> None:
    """Drain broadcast_queue and send to all clients."""
    while True:
        message = await broadcast_queue.get()
        if not _clients:
            continue
        dead = set()
        for ws in _clients:
            try:
                await ws.send(message)
            except websockets.ConnectionClosed:
                dead.add(ws)
        _clients.difference_update(dead)


async def _handler(websocket) -> None:
    """Handle a single extension client connection."""
    _clients.add(websocket)
    logger.info("Extension connected. Total clients: %d", len(_clients))
    try:
        async for message in websocket:
            message = message.strip()
            if message == "arm":
                frame = latest_frame
                if frame is not None:
                    gaze.arm(frame)
                    logger.info("Armed. Baseline recorded.")
                    await websocket.send("armed")
                else:
                    logger.warning("Arm requested but no frame available yet.")
            elif message == "disarm":
                gaze.disarm()
                logger.info("Disarmed.")
                await websocket.send("disarmed")
            else:
                logger.debug("Unknown message from extension: %s", message)
    except websockets.ConnectionClosed:
        pass
    finally:
        _clients.discard(websocket)
        logger.info("Extension disconnected. Total clients: %d", len(_clients))
        if not _clients and gaze.is_armed():
            gaze.disarm()
            logger.info("All clients disconnected. Auto-disarmed.")


async def run_server() -> None:
    """Start the WebSocket server and broadcaster. Runs forever."""
    asyncio.ensure_future(_broadcaster())
    async with websockets.serve(_handler, HOST, PORT):
        logger.info("WatchDog WS server listening on ws://%s:%d", HOST, PORT)
        await asyncio.get_event_loop().create_future()  # run forever
