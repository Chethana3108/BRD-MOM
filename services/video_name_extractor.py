
import os
import re
import subprocess
import json
import logging
from pathlib import Path

logger = logging.getLogger("uvicorn.error")


def _get_video_duration(video_path: str) -> float:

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


def _extract_frame(video_path: str, timestamp: float, output_path: str) -> bool:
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


def _get_frame_timestamps(duration: float) -> list[float]:
    if duration <= 0:

        return [5.0, 15.0, 30.0, 60.0, 120.0]

    timestamps = set()


    timestamps.add(5.0)
    timestamps.add(15.0)
    timestamps.add(30.0)


    for t in range(60, min(int(duration), 600), 120):
        timestamps.add(float(t))


    if duration > 600:
        for t in range(600, int(duration), 300):
            timestamps.add(float(t))


    timestamps.add(duration * 0.5)
    timestamps.add(duration * 0.75)


    if duration > 60:
        timestamps.add(duration - 30.0)


    timestamps = {t for t in timestamps if 0 < t < duration}

    return sorted(timestamps)


def _is_likely_name(text: str) -> bool:

    text = text.strip()


    text_clean = re.sub(r'\s*\((?:Guest|Organizer|External|Presenter|Attendee)\)\s*$', '', text, flags=re.IGNORECASE)
    text_clean = text_clean.strip()

    if not text_clean:
        return False


    if len(text_clean) < 2 or len(text_clean) > 50:
        return False


    words = text_clean.split()
    if len(words) < 1 or len(words) > 5:
        return False


    if re.search(r'\d', text_clean):
        return False


    if re.search(r'[!@#$%^&*()+=\[\]{};:"\\|<>?/~`]', text_clean):
        return False


    has_capitalized = any(w[0].isupper() for w in words if w and w[0].isalpha())
    if not has_capitalized:
        return False


    ui_keywords = {
        'mute', 'unmute', 'camera', 'share', 'chat', 'leave', 'record',
        'recording', 'meeting', 'raise', 'hand', 'more', 'actions',
        'participants', 'people', 'react', 'view', 'gallery', 'speaker',
        'together', 'mode', 'focus', 'large', 'content', 'pin', 'unpin',
        'spotlight', 'admit', 'remove', 'settings', 'turn', 'off', 'on',
        'microsoft', 'teams', 'join', 'call', 'end', 'started', 'stopped',
        'live', 'captions', 'transcription', 'breakout', 'rooms', 'lobby',
        'waiting', 'here', 'now', 'ago', 'min', 'sec', 'hrs', 'you',
        'your', 'this', 'that', 'the', 'and', 'for', 'with', 'from',
        'has', 'have', 'been', 'are', 'was', 'were', 'will', 'can',
        'not', 'all', 'new', 'old', 'add', 'edit', 'delete', 'save',
        'cancel', 'close', 'open', 'copy', 'paste', 'undo', 'redo',
    }


    lower_words = [w.lower().rstrip('.') for w in words]
    if all(w in ui_keywords for w in lower_words):
        return False


    if len(words) == 1 and len(words[0]) <= 1:
        return False

    return True


def _normalize_name(name: str) -> str:
    """Normalizes a name for deduplication comparison."""

    name = re.sub(r'\s*\((?:Guest|Organizer|External|Presenter|Attendee)\)\s*$', '', name, flags=re.IGNORECASE)

    name = name.strip().rstrip('.')

    name = re.sub(r'\s+', ' ', name)
    return name.strip()


def _deduplicate_names(names: list[str]) -> list[str]:

    if not names:
        return []


    normalized = [(n, _normalize_name(n)) for n in names]


    seen_normalized: dict[str, str] = {}
    for original, norm in normalized:
        norm_lower = norm.lower()
        if norm_lower not in seen_normalized:
            seen_normalized[norm_lower] = norm
        else:

            if len(norm) > len(seen_normalized[norm_lower]):
                seen_normalized[norm_lower] = norm

    unique_names = list(seen_normalized.values())
    final_names = []
    for name in unique_names:
        name_lower = name.lower()
        is_substring = False
        for other in unique_names:
            if other.lower() != name_lower and name_lower in other.lower():
                is_substring = True
                break
        if not is_substring:
            final_names.append(name)

    return sorted(final_names)


def extract_participant_names(video_path: str) -> list[str]:

    logger.info(f"Starting participant name extraction from video: {video_path}")

    duration = _get_video_duration(video_path)
    logger.info(f"Video duration: {duration:.1f} seconds")

    timestamps = _get_frame_timestamps(duration)
    logger.info(f"Will extract {len(timestamps)} frames at timestamps: {[f'{t:.0f}s' for t in timestamps]}")

    try:
        import easyocr
        reader = easyocr.Reader(['en'], gpu=False)
    except Exception as e:
        logger.error(f"Failed to initialize EasyOCR reader for name extraction: {e}")
        return []

    all_candidate_names: list[str] = []
    video_dir = Path(video_path).parent
    video_stem = Path(video_path).stem

    for ts in timestamps:
        frame_name = f"{video_stem}_name_frame_{int(ts)}.jpg"
        frame_path = video_dir / frame_name
        logger.debug(f"Extracting frame at {ts:.0f}s for name detection...")

        if not _extract_frame(video_path, ts, str(frame_path)):
            logger.debug(f"Could not extract frame at {ts:.0f}s, skipping.")
            continue

        try:

            full_results = reader.readtext(str(frame_path))
            for bbox, text, confidence in full_results:
                text = text.strip()
                if confidence >= 0.4 and _is_likely_name(text):
                    all_candidate_names.append(text)


            try:
                from PIL import Image
                img = Image.open(str(frame_path))
                width, height = img.size

                # Bottom strip for name labels
                bottom_crop = img.crop((0, int(height * 0.75), width, height))
                bottom_path = str(frame_path).replace('.jpg', '_bottom.jpg')
                bottom_crop.save(bottom_path)

                bottom_results = reader.readtext(bottom_path)
                for bbox, text, confidence in bottom_results:
                    text = text.strip()
                    if confidence >= 0.3 and _is_likely_name(text):
                        all_candidate_names.append(text)

                # Clean up cropped image
                if os.path.exists(bottom_path):
                    os.remove(bottom_path)

                img.close()
            except ImportError:
                logger.debug("Pillow not available, skipping bottom-crop strategy.")
            except Exception as e:
                logger.debug(f"Bottom-crop OCR failed for frame at {ts:.0f}s: {e}")

        except Exception as e:
            logger.warning(f"OCR failed on frame at {ts:.0f}s: {e}")
        finally:

            if frame_path.exists():
                try:
                    os.remove(frame_path)
                except Exception as e:
                    logger.warning(f"Failed to clean up frame {frame_path}: {e}")


    unique_names = _deduplicate_names(all_candidate_names)
    logger.info(f"Name extraction completed. Found {len(unique_names)} unique participant names: {unique_names}")
    return unique_names
