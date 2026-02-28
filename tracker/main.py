import asyncio
import logging
import concurrent.futures
import cv2
import server
import gaze

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

CAMERA_INDEX = 0
PROCESS_EVERY_N_FRAMES = 6  # process ~10 FPS at a 60 FPS camera
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480


def _read_frame(cap):
    """Blocking webcam read — runs in executor."""
    ret, frame = cap.read()
    return frame if ret else None


async def tracking_loop():
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        logger.error("Could not open webcam at index %d", CAMERA_INDEX)
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    logger.info("Webcam opened. Waiting for extension to arm...")
    loop = asyncio.get_event_loop()
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    frame_count = 0

    try:
        while True:
            frame = await loop.run_in_executor(executor, _read_frame, cap)
            if frame is None:
                logger.warning("Empty frame received, skipping.")
                continue

            # Always update latest_frame so arm() has a fresh snapshot
            server.latest_frame = frame

            frame_count += 1
            if frame_count % PROCESS_EVERY_N_FRAMES != 0:
                continue

            result = gaze.process_frame(frame)
            if result is not None:
                logger.info("State change: %s", result)
                await server.broadcast(result)
    finally:
        cap.release()
        executor.shutdown(wait=False)


async def main():
    server_task = asyncio.ensure_future(server.run_server())
    tracking_task = asyncio.ensure_future(tracking_loop())
    try:
        await asyncio.gather(server_task, tracking_task)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        server_task.cancel()
        tracking_task.cancel()
        logger.info("Shutting down.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
