
import subprocess

def extract_audio(input_path: str, audio_path: str, max_duration: int | None = None):
    cmd = [
        "ffmpeg",
        "-y",
        "-i", input_path,
        "-vn",
        "-ac", "1",
        "-ar", "16000"
    ]
    if audio_path.lower().endswith(".wav"):
        cmd.extend(["-acodec", "pcm_s16le"])
    
    if max_duration is not None and max_duration > 0:
        cmd.extend(["-t", str(max_duration)])
    cmd.append(audio_path)
    subprocess.run(cmd, check=True)
