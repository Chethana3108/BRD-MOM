import os
import subprocess
import json
import logging
from pathlib import Path

logger = logging.getLogger("uvicorn.error")

def get_video_duration(video_path: str) -> float:
    """Gets the duration of the video in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        video_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        duration_str = data.get("format", {}).get("duration")
        if duration_str:
            return float(duration_str)
    except Exception as e:
        logger.warning(f"Failed to get video duration via ffprobe: {e}")
    return 0.0

def extract_frame(video_path: str, timestamp: float, output_path: str) -> bool:
    """Extracts a single frame at a specific timestamp from the video using ffmpeg."""
    cmd = [
        "ffmpeg",
        "-y",
        "-ss", f"{timestamp:.2f}",
        "-i", video_path,
        "-vframes", "1",
        output_path
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return os.path.exists(output_path)
    except Exception as e:
        logger.warning(f"Failed to extract frame at timestamp {timestamp}: {e}")
        return False

def extract_video_ocr_texts(video_path: str) -> list[str]:
    """
    Extracts key frames from the video, runs OCR on them,
    and returns a list of unique, cleaned text snippets.
    """
    logger.info(f"Starting OCR analysis on video: {video_path}")
    duration = get_video_duration(video_path)
    logger.info(f"Video duration detected: {duration} seconds")

    timestamps = [10.0, 30.0, 60.0]
    if duration > 120.0:
        timestamps.append(120.0)
    if duration > 300.0:
        timestamps.append(300.0)
    if duration > 0.0:
        mid_time = duration / 2.0
        if mid_time not in timestamps:
            timestamps.append(mid_time)
        three_quarter_time = duration * 0.75
        if three_quarter_time not in timestamps:
            timestamps.append(three_quarter_time)
    
    timestamps = sorted(list(set([t for t in timestamps if t <= (duration if duration > 0 else 999999.0)])))
    logger.info(f"Timestamps selected for frame OCR: {timestamps}")

    try:
        import easyocr
        reader = easyocr.Reader(['en'], gpu=False)
    except Exception as e:
        logger.error(f"Failed to initialize EasyOCR reader: {e}")
        return []

    ocr_snippets = set()
    video_dir = Path(video_path).parent
    video_stem = Path(video_path).stem

    for ts in timestamps:
        frame_name = f"{video_stem}_ocr_frame_{int(ts)}.jpg"
        frame_path = video_dir / frame_name
        
        logger.info(f"Extracting frame at {ts}s to {frame_path}...")
        if extract_frame(video_path, ts, str(frame_path)):
            try:
                results = reader.readtext(str(frame_path))
                for bbox, text, confidence in results:
                    cleaned_text = text.strip()
                    if 3 <= len(cleaned_text) <= 40:
                        ocr_snippets.add(cleaned_text)
            except Exception as e:
                logger.error(f"Failed to perform OCR on frame at {ts}s: {e}")
            finally:
                if frame_path.exists():
                    try:
                        os.remove(frame_path)
                    except Exception as e:
                        logger.warning(f"Failed to clean up temporary frame {frame_path}: {e}")
        else:
            logger.warning(f"Could not extract frame at {ts}s.")

    ocr_list = sorted(list(ocr_snippets))
    logger.info(f"OCR frame analysis completed. Found {len(ocr_list)} unique snippets.")
    logger.debug(f"OCR snippets: {ocr_list}")
    return ocr_list
