import uuid
import time
import logging
import threading
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse

from services.audio_extractor import extract_audio
from services.transcriber import transcribe_audio
from services.deepseek_service import generate_documents
from services.doc_generator import create_mom_doc, create_brd_doc

# Setup logger to output to console through uvicorn
logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="AI MOM & BRD Generator")

UPLOAD_DIR = Path("uploads")
OUTPUT_DIR = Path("output")

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

SUPPORTED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".wma"}
SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov", ".flv", ".webm", ".wmv"}

# Global lock to prevent multiple heavy CPU transcriptions in parallel
processing_lock = threading.Lock()

@app.post("/upload-and-generate")
def upload_and_generate(file: UploadFile = File(...), max_duration: int | None = None):
    # Non-blocking lock check
    if not processing_lock.acquire(blocking=False):
        logger.warning("Rejecting request: another transcription job is already running.")
        raise HTTPException(
            status_code=429,
            detail="Another transcription job is already in progress on this server. Please wait for it to finish."
        )

    try:
        job_id = str(uuid.uuid4())
        filename = file.filename or "uploaded_file"
        logger.info(f"[{job_id}] Starting job for file: {filename} (max_duration={max_duration})")
        
        # File type validation
        file_ext = Path(filename).suffix.lower()
        is_audio = file_ext in SUPPORTED_AUDIO_EXTENSIONS or (file.content_type and file.content_type.startswith("audio/"))
        is_video = file_ext in SUPPORTED_VIDEO_EXTENSIONS or (file.content_type and file.content_type.startswith("video/"))

        if not (is_audio or is_video):
            logger.warning(f"[{job_id}] Rejecting request: unsupported file format '{filename}' (type: {file.content_type})")
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {file_ext or file.content_type}. Please upload a valid audio or video file."
            )

        file_type_str = "audio" if is_audio else "video"
        start_time = time.time()

        input_path = UPLOAD_DIR / f"{job_id}_{filename}"
        audio_path = UPLOAD_DIR / f"{job_id}.mp3"

        # Save file synchronously to prevent blocking the event loop
        save_start = time.time()
        try:
            with open(input_path, "wb") as f:
                f.write(file.file.read())
            logger.info(f"[{job_id}] {file_type_str.capitalize()} file saved in {time.time() - save_start:.2f}s")
        except Exception as e:
            logger.error(f"[{job_id}] Failed to save {file_type_str} file: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to save {file_type_str} file: {e}")

        # Extract video metadata, OCR text, and participant names if it is a video file
        video_metadata = None
        ocr_texts = None
        participant_names = None
        if is_video:
            try:
                from services.video_metadata_service import extract_video_metadata
                video_metadata = extract_video_metadata(str(input_path))
                logger.info(f"[{job_id}] Extracted video metadata: {video_metadata}")
            except Exception as e:
                logger.warning(f"[{job_id}] Failed to extract video metadata: {e}")

            try:
                from services.video_ocr_service import extract_video_ocr_texts
                ocr_start = time.time()
                ocr_texts = extract_video_ocr_texts(str(input_path))
                logger.info(f"[{job_id}] Extracted OCR texts in {time.time() - ocr_start:.2f}s: {ocr_texts}")
            except Exception as e:
                logger.warning(f"[{job_id}] Failed to run video OCR: {e}")

            try:
                from services.video_name_extractor import extract_participant_names
                names_start = time.time()
                participant_names = extract_participant_names(str(input_path))
                logger.info(f"[{job_id}] Extracted participant names in {time.time() - names_start:.2f}s: {participant_names}")
            except Exception as e:
                logger.warning(f"[{job_id}] Failed to extract participant names: {e}")

        # Extract/process audio synchronously
        extract_start = time.time()
        try:
            extract_audio(str(input_path), str(audio_path), max_duration)
            logger.info(f"[{job_id}] Audio processed in {time.time() - extract_start:.2f}s")
        except Exception as e:
            logger.error(f"[{job_id}] Failed to process audio: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to process audio: {e}")

        # Transcribe audio synchronously
        transcribe_start = time.time()
        try:
            transcript = transcribe_audio(str(audio_path))
            logger.info(f"[{job_id}] Transcription completed in {time.time() - transcribe_start:.2f}s")
        except Exception as e:
            logger.error(f"[{job_id}] Failed to transcribe audio: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to transcribe audio: {e}")

        # Generate documents using DeepSeek API
        llm_start = time.time()
        try:
            mom_data, brd_data = generate_documents(transcript, video_metadata, ocr_texts, participant_names)
            logger.info(f"[{job_id}] Documents generated via DeepSeek in {time.time() - llm_start:.2f}s")
        except Exception as e:
            logger.error(f"[{job_id}] Failed to generate documents from LLM: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to generate documents: {e}")

        # Generate DOCX files
        doc_start = time.time()
        mom_file = OUTPUT_DIR / f"{job_id}_MOM.docx"
        brd_file = OUTPUT_DIR / f"{job_id}_BRD.docx"
        
        try:
            create_mom_doc(mom_data, str(mom_file))
            create_brd_doc(brd_data, str(brd_file))
            logger.info(f"[{job_id}] Word documents saved in {time.time() - doc_start:.2f}s")
        except Exception as e:
            logger.error(f"[{job_id}] Failed to write Word documents: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to create Word documents: {e}")

        total_time = time.time() - start_time
        logger.info(f"[{job_id}] Job {job_id} finished successfully in {total_time:.2f}s")

        return {
            "job_id": job_id,
            "transcript_preview": transcript[:500],
            "mom_download": f"/download/mom/{job_id}",
            "brd_download": f"/download/brd/{job_id}"
        }
    finally:
        # Always release the lock so the server can accept new jobs
        processing_lock.release()

@app.get("/download/mom/{job_id}")
def download_mom(job_id: str):
    file = OUTPUT_DIR / f"{job_id}_MOM.docx"
    if not file.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path=file,
        filename=f"{job_id}_MOM.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

@app.get("/download/brd/{job_id}")
def download_brd(job_id: str):
    file = OUTPUT_DIR / f"{job_id}_BRD.docx"
    if not file.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path=file,
        filename=f"{job_id}_BRD.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
