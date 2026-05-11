import os
import tempfile

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from app.state import state

router = APIRouter()

_whisper_model = None


def _get_whisper():
    global _whisper_model
    if _whisper_model is None:
        try:
            from faster_whisper import WhisperModel
            _whisper_model = WhisperModel("base", device="cpu", compute_type="int8")
        except Exception:
            pass
    return _whisper_model


@router.post("/voice/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    suffix = ".webm"
    if file.filename:
        _, ext = os.path.splitext(file.filename)
        if ext:
            suffix = ext

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        content = await file.read()
        tmp.write(content)
        tmp.close()
        text = await _transcribe(tmp.name)
        return JSONResponse({"ok": True, "text": text})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


async def _transcribe(audio_path: str) -> str:
    model = _get_whisper()
    if model is not None:
        try:
            import asyncio
            segments, _ = await asyncio.to_thread(
                model.transcribe, audio_path, language="zh", beam_size=5
            )
            texts = [s.text for s in segments]
            return "".join(texts)
        except Exception:
            pass

    try:
        import aiohttp
        async with aiohttp.ClientSession() as s:
            with open(audio_path, "rb") as f:
                data = aiohttp.FormData()
                data.add_field("file", f, filename="audio.webm", content_type="audio/webm")
                async with s.post(
                    f"http://127.0.0.1:8001/voice/transcribe_fallback",
                    data=data,
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as resp:
                    if resp.status == 200:
                        result = await resp.json()
                        return result.get("text", "")
    except Exception:
        pass

    raise Exception("语音转录服务不可用。请安装 faster-whisper: pip install faster-whisper")
