import os
import shutil
import logging
import threading
import subprocess
from pathlib import Path
from typing import Any
from concurrent.futures import ThreadPoolExecutor
from config import (
    WHISPER_MODEL_NAME,
    WHISPER_BACKEND,
    WHISPER_COMPUTE_TYPE,
    WHISPER_CPU_THREADS,
    WHISPER_CHUNK_DURATION,
    WHISPER_CONCURRENT_CHUNKS
)


logger = logging.getLogger("uvicorn.error")

_model_lock = threading.Lock()
_global_model = None
_loaded_backend = None

def get_model():
    global _global_model, _loaded_backend
    with _model_lock:
        if _global_model is not None:
            return _global_model, _loaded_backend

        backend = WHISPER_BACKEND.lower()
        model_name = WHISPER_MODEL_NAME
        logger.info(f"Loading Whisper model '{model_name}' using backend '{backend}'...")

        if backend == "faster-whisper":
            try:
                from faster_whisper import WhisperModel  
                
                if WHISPER_CPU_THREADS:
                    threads = int(WHISPER_CPU_THREADS)
                else:
                    cpu_count = os.cpu_count()
                    threads = cpu_count if cpu_count is not None else 4
                
                compute_type = WHISPER_COMPUTE_TYPE or "int8"
                logger.info(f"Setting Whisper CPU threads to: {threads}, compute_type: {compute_type}")
                
                _global_model = WhisperModel(
                    model_name,
                    device="cpu",
                    compute_type=compute_type,
                    cpu_threads=threads
                )
                _loaded_backend = "faster-whisper"
                logger.info("Successfully loaded faster-whisper model.")
            except Exception as e:
                logger.error(f"Failed to load faster-whisper ({e}). Falling back to openai-whisper.")
                import whisper  
                import torch
                if WHISPER_CPU_THREADS:
                    torch.set_num_threads(int(WHISPER_CPU_THREADS))
                _global_model = whisper.load_model(model_name)
                _loaded_backend = "openai-whisper"
                logger.info("Successfully loaded standard openai-whisper fallback model.")
        else:
            import whisper  
            import torch
            if WHISPER_CPU_THREADS:
                torch.set_num_threads(int(WHISPER_CPU_THREADS))
            _global_model = whisper.load_model(model_name)
            _loaded_backend = "openai-whisper"
            logger.info("Successfully loaded standard openai-whisper model.")

        return _global_model, _loaded_backend

def split_audio(audio_path: str, chunk_time: int = 900) -> list[str]:
    """
    Splits the audio file into chunks of `chunk_time` seconds using ffmpeg.
    Returns a list of paths to the created chunk files.
    """
    audio_dir = Path(audio_path).parent
    audio_stem = Path(audio_path).stem
    audio_ext = Path(audio_path).suffix
    chunk_dir = audio_dir / f"{audio_stem}_chunks"
    
    if chunk_dir.exists():
        shutil.rmtree(chunk_dir, ignore_errors=True)
    chunk_dir.mkdir(parents=True, exist_ok=True)
    
    chunk_pattern = chunk_dir / f"chunk_%03d{audio_ext}"
    cmd = [
        "ffmpeg",
        "-y",
        "-i", audio_path,
        "-f", "segment",
        "-segment_time", str(chunk_time),
        "-c", "copy",
        str(chunk_pattern)
    ]
    logger.info(f"Splitting audio file into {chunk_time}s chunks...")
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        chunks = sorted([str(p) for p in chunk_dir.glob(f"chunk_*{audio_ext}")])
        logger.info(f"Audio split successfully. Total chunks: {len(chunks)}")
        return chunks
    except Exception as e:
        logger.error(f"Failed to split audio using ffmpeg: {e}")
        return []

def transcribe_audio(audio_path: str) -> str:
    model, backend = get_model()
    model_any: Any = model
    logger.info(f"Starting transcription analysis on audio: {audio_path}")

    try:
        if backend == "faster-whisper":
            _, info = model_any.transcribe(
                audio_path,
                beam_size=1,
                task="transcribe",
                condition_on_previous_text=False
            )
            detected_lang = str(info.language)
            logger.info(f"faster-whisper Language detection: detected '{detected_lang}' (probability: {info.language_probability:.2f})")
        else:
            import whisper  
            audio = whisper.load_audio(audio_path)
            audio_30s = whisper.pad_or_trim(audio)
            mel = whisper.log_mel_spectrogram(audio_30s).to(model_any.device)
            _, probs = model_any.detect_language(mel)
            probs_dict: dict[str, float] = probs
            detected_lang = max(probs_dict, key=lambda k: probs_dict[k])
            logger.info(f"openai-whisper Language detection: detected '{detected_lang}'")
    except Exception as e:
        logger.warning(f"Language detection failed: {e}. Defaulting to 'unknown'.")
        detected_lang = "unknown"

    is_english_model = WHISPER_MODEL_NAME.endswith(".en")
    if is_english_model or detected_lang == "en":
        task = "transcribe"
    else:
        task = "translate"

    logger.info(f"Determined Whisper task: '{task}'")

    chunks = []
    if WHISPER_CHUNK_DURATION > 0:
        chunks = split_audio(audio_path, WHISPER_CHUNK_DURATION)

    if len(chunks) > 1:
        workers = min(len(chunks), WHISPER_CONCURRENT_CHUNKS)
        logger.info(f"Processing transcription in parallel using {workers} threads...")
        
        def transcribe_chunk(chunk_path: str) -> str:
            m, b = get_model()
            m_any: Any = m
            if b == "faster-whisper":
                segments, _ = m_any.transcribe(
                    chunk_path,
                    beam_size=1,
                    task=task,
                    vad_filter=True,
                    condition_on_previous_text=False
                )
                return "".join(segment.text for segment in segments)
            else:
                result = m_any.transcribe(
                    chunk_path,
                    fp16=False,
                    beam_size=1,
                    task=task,
                    condition_on_previous_text=False
                )
                return str(result["text"])

        try:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                results = list(executor.map(transcribe_chunk, chunks))
            result_text = " ".join(results).strip()
        finally:
            if chunks:
                chunk_dir = Path(chunks[0]).parent
                shutil.rmtree(chunk_dir, ignore_errors=True)
    else:
        logger.info(f"Processing transcription sequentially on a single file...")
        if backend == "faster-whisper":
            segments, _ = model_any.transcribe(
                audio_path,
                beam_size=1,
                task=task,
                vad_filter=True,
                condition_on_previous_text=False
            )
            result_text = "".join(segment.text for segment in segments)
        else:
            result = model_any.transcribe(
                audio_path,
                fp16=False,
                beam_size=1,
                task=task,
                condition_on_previous_text=False
            )
            result_text = str(result["text"])

        if chunks:
            chunk_dir = Path(chunks[0]).parent
            shutil.rmtree(chunk_dir, ignore_errors=True)

    logger.info("Transcription completed.")
    return result_text
