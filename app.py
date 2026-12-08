import hashlib
import io
import os
import platform
import shutil
import subprocess
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from anyio import to_thread
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response

try:
    import psutil
except ImportError:
    psutil = None

try:
    import edge_tts
except ImportError:
    edge_tts = None

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
VOICE_API_KEY = os.environ.get("VOICE_API_KEY", "").strip()
VOICE_ENGINE_SETTING = os.environ.get("VOICE_ENGINE", "auto").strip().lower() or "auto"
EDGE_VOICE_OVERRIDE = os.environ.get("VOICE_EDGE_VOICE", "").strip()

_STARTED_AT = time.time()
_tts_lock = threading.RLock()
_tts_instance = None
_torch_mod: Any = None
_np_mod: Any = None
_sf_mod: Any = None
_latents_cache: Dict[str, Tuple[Any, Any]] = {}
_speaker_wav_cache: Dict[str, str] = {}
_cache_dir = Path(tempfile.gettempdir()) / "weightgoals_voice_cache"
_cache_dir.mkdir(parents=True, exist_ok=True)


def _has_coqui_installed() -> bool:
    try:
        import importlib.util
        return (
            importlib.util.find_spec("torch") is not None
            and importlib.util.find_spec("TTS") is not None
        )
    except Exception:
        return False


def resolve_active_engine() -> str:
    if VOICE_ENGINE_SETTING in ("edge", "edge-tts", "lightweight"):
        return "edge"
    if VOICE_ENGINE_SETTING in ("yourtts", "xtts", "coqui"):
        return "coqui"
    return "coqui" if _has_coqui_installed() else "edge"


ACTIVE_ENGINE = resolve_active_engine()


def _detect_coqui_config() -> Tuple[str, str, bool]:
    if ACTIVE_ENGINE != "coqui":
        return "edge-tts-neural", "cpu", False
    try:
        import torch
        device = "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        device = "cpu"
    default_model = (
        "tts_models/multilingual/multi-dataset/xtts_v2"
        if device == "cuda"
        else "tts_models/multilingual/multi-dataset/your_tts"
    )
    model_name = (
        os.environ.get("VOICE_CLONE_MODEL")
        or os.environ.get("XTTS_MODEL_NAME")
        or default_model
    )
    is_xtts = "xtts" in model_name.lower()
    return model_name, device, is_xtts


MODEL_NAME, DEVICE, IS_XTTS = _detect_coqui_config()


def resolve_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found

    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        winget_link = Path(local_app) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
        if winget_link.is_file():
            os.environ["PATH"] = str(winget_link.parent) + os.pathsep + os.environ.get("PATH", "")
            return str(winget_link)

        packages_dir = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if packages_dir.is_dir():
            for match in packages_dir.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"):
                os.environ["PATH"] = str(match.parent) + os.pathsep + os.environ.get("PATH", "")
                return str(match)

    return "ffmpeg"


FFMPEG_BIN = resolve_ffmpeg()


def _soundfile_torchaudio_load(uri, *args, **kwargs):
    import soundfile as sf
    import torch

    data, sr = sf.read(str(uri), dtype="float32", always_2d=True)
    return torch.from_numpy(data.T.copy()), sr


def get_tts():
    global _tts_instance, _torch_mod, _np_mod, _sf_mod
    if ACTIVE_ENGINE != "coqui":
        return None
    if _tts_instance is None:
        with _tts_lock:
            if _tts_instance is None:
                import numpy as np
                import soundfile as sf
                import torch
                import torchaudio

                # Avoid torchcodec/FFmpeg shared-DLL issues in PyTorch 2.9+ since we convert inputs via ffmpeg
                torchaudio.load = _soundfile_torchaudio_load
                from TTS.api import TTS

                _torch_mod = torch
                _np_mod = np
                _sf_mod = sf
                _tts_instance = TTS(MODEL_NAME).to(DEVICE)
    return _tts_instance


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if ACTIVE_ENGINE == "coqui":
        # Preload the TTS model in the background so the first UI request responds quickly
        threading.Thread(target=get_tts, daemon=True).start()
    yield


app = FastAPI(title="WeightGoals Voice Cloning Service", version="1.2.0", lifespan=lifespan)


def convert_to_wav(audio_bytes: bytes, suffix: str, out_wav_path: str, sample_rate: int = 22050) -> None:
    """Convert any uploaded audio format (mp3, m4a, ogg, wav, webm) to mono WAV via ffmpeg."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix or ".bin") as src_file:
        src_file.write(audio_bytes)
        src_path = src_file.name

    try:
        cmd = [
            FFMPEG_BIN,
            "-y",
            "-i",
            src_path,
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-vn",
            out_wav_path,
        ]
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if proc.returncode != 0:
            if suffix.lower() == ".wav" and _sf_mod is not None:
                data, sr = _sf_mod.read(io.BytesIO(audio_bytes))
                _sf_mod.write(out_wav_path, data, sr)
            else:
                err_msg = proc.stderr.decode("utf-8", errors="ignore").strip()
                raise HTTPException(
                    status_code=500,
                    detail=f"Audio conversion failed (ensure ffmpeg is installed): {err_msg}",
                )
    finally:
        if os.path.exists(src_path):
            os.remove(src_path)


def get_cached_speaker_wav(speaker_bytes: bytes, suffix: str) -> str:
    speaker_hash = hashlib.sha256(speaker_bytes).hexdigest()
    cached_path = _speaker_wav_cache.get(speaker_hash)
    if cached_path and os.path.exists(cached_path):
        return cached_path

    target_path = str(_cache_dir / f"spk_{speaker_hash[:16]}.wav")
    if not os.path.exists(target_path):
        convert_to_wav(speaker_bytes, suffix, target_path, sample_rate=22050 if IS_XTTS else 16000)

    if len(_speaker_wav_cache) >= 32:
        _speaker_wav_cache.clear()
    _speaker_wav_cache[speaker_hash] = target_path
    return target_path


def get_xtts_latents(tts_api, speaker_bytes: bytes, suffix: str):
    speaker_hash = hashlib.sha256(speaker_bytes).hexdigest()
    if speaker_hash in _latents_cache:
        return _latents_cache[speaker_hash]

    wav_path = get_cached_speaker_wav(speaker_bytes, suffix)
    xtts_model = tts_api.synthesizer.tts_model
    gpt_cond_latent, speaker_embedding = xtts_model.get_conditioning_latents(audio_path=[wav_path])
    if len(_latents_cache) >= 32:
        _latents_cache.clear()
    _latents_cache[speaker_hash] = (gpt_cond_latent, speaker_embedding)
    return gpt_cond_latent, speaker_embedding


def map_yourtts_language(language: str) -> str:
    prefix = (language or "en").strip().lower().split("-")[0].split("_")[0]
    if prefix == "fr":
        return "fr-fr"
    if prefix == "pt":
        return "pt-br"
    return "en"


def map_edge_voice(language: str) -> str:
    if EDGE_VOICE_OVERRIDE:
        return EDGE_VOICE_OVERRIDE
    prefix = (language or "en").strip().lower().split("-")[0].split("_")[0]
    return {
        "en": "en-US-AriaNeural",
        "fr": "fr-FR-DeniseNeural",
        "pt": "pt-BR-FranciscaNeural",
        "es": "es-ES-ElviraNeural",
        "de": "de-DE-KatjaNeural",
        "it": "it-IT-ElsaNeural",
    }.get(prefix, "en-US-AriaNeural")


def apply_speed_with_ffmpeg(wav_samples, sample_rate: int, speed: float) -> bytes:
    buf = io.BytesIO()
    _sf_mod.write(buf, wav_samples, sample_rate, format="WAV")
    raw_bytes = buf.getvalue()
    if abs(speed - 1.0) <= 0.02:
        return raw_bytes

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as in_f:
        in_f.write(raw_bytes)
        in_path = in_f.name
    out_path = in_path + ".spd.wav"
    try:
        proc = subprocess.run(
            [FFMPEG_BIN, "-y", "-i", in_path, "-filter:a", f"atempo={speed:.2f}", out_path],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode == 0 and os.path.exists(out_path):
            return Path(out_path).read_bytes()
        return raw_bytes
    finally:
        for p in (in_path, out_path):
            if os.path.exists(p):
                os.remove(p)


def _run_coqui_synthesis(cleaned_text: str, lang: str, clamped_speed: float, audio_bytes: bytes, suffix: str) -> bytes:
    with _tts_lock:
        tts_api = get_tts()
        if IS_XTTS:
            gpt_cond_latent, speaker_embedding = get_xtts_latents(tts_api, audio_bytes, suffix)
            xtts_model = tts_api.synthesizer.tts_model
            out = xtts_model.inference(
                text=cleaned_text,
                language=lang,
                gpt_cond_latent=gpt_cond_latent,
                speaker_embedding=speaker_embedding,
                speed=clamped_speed,
            )
            wav_buffer = io.BytesIO()
            _sf_mod.write(wav_buffer, out["wav"], 24000, format="WAV")
            return wav_buffer.getvalue()

        speaker_wav_path = get_cached_speaker_wav(audio_bytes, suffix)
        mapped_lang = map_yourtts_language(lang)
        wav_list = tts_api.tts(
            text=cleaned_text,
            speaker_wav=speaker_wav_path,
            language=mapped_lang,
            split_sentences=True,
        )
        wav_arr = _np_mod.asarray(wav_list, dtype=_np_mod.float32)
        sr = int(getattr(tts_api.synthesizer, "output_sample_rate", 16000) or 16000)
        return apply_speed_with_ffmpeg(wav_arr, sr, clamped_speed)


async def _run_edge_synthesis(cleaned_text: str, lang: str, clamped_speed: float) -> Tuple[bytes, str]:
    if edge_tts is None:
        raise HTTPException(
            status_code=500,
            detail="Lightweight engine selected (VOICE_ENGINE=edge), but edge-tts package is not installed.",
        )

    voice = map_edge_voice(lang)
    pct = int(round((clamped_speed - 1.0) * 100))
    rate_str = f"{pct:+d}%"

    communicate = edge_tts.Communicate(cleaned_text, voice=voice, rate=rate_str)
    mp3_buffer = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            mp3_buffer.write(chunk["data"])

    mp3_bytes = mp3_buffer.getvalue()
    if not mp3_bytes:
        raise HTTPException(status_code=502, detail="edge-tts returned empty audio stream.")

    if _is_ffmpeg_available():
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as out_f:
            out_wav_path = out_f.name
        try:
            convert_to_wav(mp3_bytes, ".mp3", out_wav_path, sample_rate=24000)
            return Path(out_wav_path).read_bytes(), "audio/wav"
        finally:
            if os.path.exists(out_wav_path):
                os.remove(out_wav_path)

    return mp3_bytes, "audio/mpeg"


def _get_memory_rss_mb() -> Optional[float]:
    if psutil is not None:
        try:
            rss = psutil.Process(os.getpid()).memory_info().rss
            return round(rss / (1024 * 1024), 1)
        except Exception:
            pass
    return None


def _is_ffmpeg_available() -> bool:
    try:
        proc = subprocess.run(
            [FFMPEG_BIN, "-version"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def verify_api_key(x_voice_api_key: Optional[str]) -> None:
    if VOICE_API_KEY and (x_voice_api_key or "").strip() != VOICE_API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized: invalid X-Voice-Api-Key.")


@app.get("/")
def root():
    return {
        "service": "WeightGoals Voice Cloning Service",
        "status": "ok",
        "engine": ACTIVE_ENGINE,
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
def health(x_voice_api_key: Optional[str] = Header(default=None)):
    auth_valid = (not VOICE_API_KEY) or ((x_voice_api_key or "").strip() == VOICE_API_KEY)
    loaded = True if ACTIVE_ENGINE == "edge" else (_tts_instance is not None)
    return {
        "status": "ok",
        "engine": ACTIVE_ENGINE,
        "model": MODEL_NAME,
        "device": DEVICE,
        "loaded": loaded,
        "authRequired": bool(VOICE_API_KEY),
        "authValid": auth_valid,
    }


@app.get("/diagnostics")
def diagnostics(x_voice_api_key: Optional[str] = Header(default=None)):
    verify_api_key(x_voice_api_key)
    cache_files = list(_cache_dir.glob("*")) if _cache_dir.is_dir() else []
    torch_version = None
    cuda_available = False
    if ACTIVE_ENGINE == "coqui" and _torch_mod is not None:
        torch_version = _torch_mod.__version__
        cuda_available = bool(_torch_mod.cuda.is_available())
    elif ACTIVE_ENGINE == "coqui":
        try:
            import torch
            torch_version = torch.__version__
            cuda_available = bool(torch.cuda.is_available())
        except Exception:
            pass

    return {
        "status": "ok",
        "engine": ACTIVE_ENGINE,
        "engineSetting": VOICE_ENGINE_SETTING,
        "uptimeSeconds": round(time.time() - _STARTED_AT, 1),
        "pythonVersion": platform.python_version(),
        "platform": platform.platform(),
        "torchVersion": torch_version or "not-loaded (edge lightweight mode)",
        "cudaAvailable": cuda_available,
        "device": DEVICE,
        "model": MODEL_NAME,
        "isXtts": IS_XTTS,
        "modelLoaded": True if ACTIVE_ENGINE == "edge" else (_tts_instance is not None),
        "edgeTtsAvailable": edge_tts is not None,
        "ffmpegBin": FFMPEG_BIN,
        "ffmpegAvailable": _is_ffmpeg_available(),
        "cacheDir": str(_cache_dir),
        "cachedFilesCount": len(cache_files),
        "speakerWavCacheEntries": len(_speaker_wav_cache),
        "latentsCacheEntries": len(_latents_cache),
        "memoryRssMb": _get_memory_rss_mb(),
        "authRequired": bool(VOICE_API_KEY),
    }


@app.post("/preload")
async def preload(x_voice_api_key: Optional[str] = Header(default=None)):
    verify_api_key(x_voice_api_key)
    t0 = time.perf_counter()
    if ACTIVE_ENGINE == "coqui":
        await to_thread.run_sync(get_tts)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "status": "ok",
        "engine": ACTIVE_ENGINE,
        "loaded": True if ACTIVE_ENGINE == "edge" else (_tts_instance is not None),
        "model": MODEL_NAME,
        "device": DEVICE,
        "elapsedMs": elapsed_ms,
    }


@app.post("/cache/clear")
def clear_cache(x_voice_api_key: Optional[str] = Header(default=None)):
    verify_api_key(x_voice_api_key)
    with _tts_lock:
        _speaker_wav_cache.clear()
        _latents_cache.clear()
        removed = 0
        if _cache_dir.is_dir():
            for item in _cache_dir.glob("*"):
                if item.is_file():
                    try:
                        item.unlink()
                        removed += 1
                    except OSError:
                        pass
    return {"status": "ok", "removedFiles": removed}


@app.post("/synthesize")
async def synthesize(
    text: str = Form(...),
    language: str = Form("en"),
    speed: float = Form(1.0),
    speaker_audio: Optional[UploadFile] = File(default=None),
    x_voice_api_key: Optional[str] = Header(default=None),
):
    verify_api_key(x_voice_api_key)
    cleaned_text = (text or "").strip()
    if not cleaned_text:
        raise HTTPException(status_code=400, detail="Text is required.")

    clamped_speed = max(0.5, min(2.0, float(speed or 1.0)))
    lang = (language or "en").strip().lower() or "en"
    t0 = time.perf_counter()

    if ACTIVE_ENGINE == "edge":
        out_bytes, media_type = await _run_edge_synthesis(cleaned_text, lang, clamped_speed)
        elapsed_ms = int(round((time.perf_counter() - t0) * 1000.0))
        return Response(
            content=out_bytes,
            media_type=media_type,
            headers={"X-Synthesis-Ms": str(elapsed_ms), "X-Voice-Engine": "edge-tts"},
        )

    if speaker_audio is None:
        raise HTTPException(status_code=400, detail="Speaker audio file is required for Coqui voice cloning.")
    audio_bytes = await speaker_audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Speaker audio file is empty.")

    suffix = Path(speaker_audio.filename or "speaker.wav").suffix or ".wav"
    wav_bytes = await to_thread.run_sync(_run_coqui_synthesis, cleaned_text, lang, clamped_speed, audio_bytes, suffix)
    elapsed_ms = int(round((time.perf_counter() - t0) * 1000.0))
    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={"X-Synthesis-Ms": str(elapsed_ms), "X-Voice-Engine": "coqui"},
    )
