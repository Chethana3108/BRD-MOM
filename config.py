
import os
from dotenv import load_dotenv

load_dotenv()

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

WHISPER_MODEL_NAME = os.getenv("WHISPER_MODEL_NAME", "tiny")
WHISPER_BACKEND = os.getenv("WHISPER_BACKEND", "faster-whisper")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
WHISPER_CPU_THREADS = os.getenv("WHISPER_CPU_THREADS", "")
WHISPER_CHUNK_DURATION = int(os.getenv("WHISPER_CHUNK_DURATION", "900"))
WHISPER_CONCURRENT_CHUNKS = int(os.getenv("WHISPER_CONCURRENT_CHUNKS", "4"))

