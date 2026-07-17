import subprocess
import json
import os
import re
from datetime import datetime

def extract_video_metadata(video_path: str) -> dict:

    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
    except Exception:
        data = {}

    metadata = {
        "duration": "Not Specified",
        "date": "Not Specified",
        "time": "Not Specified"
    }

    duration_secs = 0.0
    if "format" in data and "duration" in data["format"]:
        try:
            duration_secs = float(data["format"]["duration"])
        except ValueError:
            pass
    elif "streams" in data:
        for stream in data["streams"]:
            if "duration" in stream:
                try:
                    duration_secs = float(stream["duration"])
                    break
                except ValueError:
                    pass

    if duration_secs > 0:
        hrs = int(duration_secs // 3600)
        mins = int((duration_secs % 3600) // 60)
        secs = int(duration_secs % 60)
        parts = []
        if hrs > 0:
            parts.append(f"{hrs} hour" + ("s" if hrs > 1 else ""))
        if mins > 0:
            parts.append(f"{mins} minute" + ("s" if mins > 1 else ""))
        if secs > 0 or not parts:
            parts.append(f"{secs} second" + ("s" if secs > 1 else ""))
        metadata["duration"] = " ".join(parts)

    creation_time_str = None
    if "format" in data and "tags" in data["format"]:
        creation_time_str = data["format"]["tags"].get("creation_time")
    if not creation_time_str and "streams" in data:
        for stream in data["streams"]:
            if "tags" in stream:
                creation_time_str = stream["tags"].get("creation_time")
                if creation_time_str:
                    break

    if creation_time_str:
        try:
            cleaned_time = re.sub(r'\.\d+Z$', 'Z', creation_time_str)
            if cleaned_time.endswith('Z'):
                dt = datetime.strptime(cleaned_time, "%Y-%m-%dT%H:%M:%SZ")
            else:
                dt = datetime.fromisoformat(creation_time_str)
            metadata["date"] = dt.strftime("%B %d, %Y")
            metadata["time"] = dt.strftime("%I:%M %p")
        except Exception:
            pass

    filename = os.path.basename(video_path)
    
    date_match = re.search(r'(\d{4})[-_](\d{2})[-_](\d{2})', filename)
    if date_match:
        try:
            yyyy, mm, dd = date_match.groups()
            dt_date = datetime(int(yyyy), int(mm), int(dd))
            if metadata["date"] == "Not Specified":
                metadata["date"] = dt_date.strftime("%B %d, %Y")
        except Exception:
            pass

    if date_match:
        date_end = date_match.end()
        time_match = re.search(r'(\d{2})[-_](\d{2})[-_](\d{2})', filename[date_end:])
        if time_match:
            try:
                hh, mi, ss = time_match.groups()
                dt_time = datetime(2000, 1, 1, int(hh), int(mi), int(ss))
                if metadata["time"] == "Not Specified":
                    metadata["time"] = dt_time.strftime("%I:%M %p")
            except Exception:
                pass

    if metadata["date"] == "Not Specified":
        pattern2 = re.search(r'(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})', filename)
        if pattern2:
            try:
                yyyy, mm, dd, hh, mi, ss = pattern2.groups()
                dt_datetime = datetime(int(yyyy), int(mm), int(dd), int(hh), int(mi), int(ss))
                metadata["date"] = dt_datetime.strftime("%B %d, %Y")
                metadata["time"] = dt_datetime.strftime("%I:%M %p")
            except Exception:
                pass

    if metadata["date"] == "Not Specified":
        try:
            ctime = os.path.getctime(video_path)
            dt = datetime.fromtimestamp(ctime)
            metadata["date"] = dt.strftime("%B %d, %Y")
            metadata["time"] = dt.strftime("%I:%M %p")
        except Exception:
            pass

    return metadata
