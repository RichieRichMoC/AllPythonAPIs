import io
import json
import os
import wave
from typing import Any, Dict, Optional

import httpx
import numpy as np
import soundfile as sf
import streamlit as st

st.set_page_config(
    page_title="VoiceCloningService - Troubleshooting & API Studio",
    page_icon="🎙️",
    layout="wide",
)

DEFAULT_API_URL = os.environ.get("VOICE_API_URL", "http://127.0.0.1:8005").rstrip("/")
_space_host = os.environ.get("SPACE_HOST", "").strip().rstrip("/")
DEFAULT_PUBLIC_URL = (
    os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    or (f"https://{_space_host}" if _space_host else "")
)
DEFAULT_SAMPLE_TEXT = (
    "Every healthy choice I make today moves me steadily toward my weight goal with strength and calm."
)


def build_headers(api_key: str) -> Dict[str, str]:
    cleaned = (api_key or "").strip()
    return {"X-Voice-Api-Key": cleaned} if cleaned else {}


def generate_test_wav_bytes(duration_sec: float = 2.0, sample_rate: int = 16000) -> bytes:
    """Create a synthetic voice-like harmonic test tone WAV so pipeline tests work even without a mic file."""
    t = np.linspace(0, duration_sec, int(sample_rate * duration_sec), endpoint=False)
    signal = (
        0.35 * np.sin(2 * np.pi * 165.0 * t)
        + 0.20 * np.sin(2 * np.pi * 330.0 * t)
        + 0.10 * np.sin(2 * np.pi * 495.0 * t)
    )
    envelope = np.sin(np.pi * np.clip(t / duration_sec, 0.0, 1.0)) ** 0.3
    audio = np.asarray(signal * envelope, dtype=np.float32)
    buf = io.BytesIO()
    sf.write(buf, audio, sample_rate, format="WAV")
    return buf.getvalue()


def inspect_wav_bytes(wav_bytes: bytes) -> Dict[str, Any]:
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            channels = wf.getnchannels()
            duration = round(frames / float(rate), 2) if rate else 0.0
            return {"sampleRate": rate, "channels": channels, "durationSec": duration}
    except Exception:
        return {}


def safe_get_json(url: str, headers: Dict[str, str], timeout: float = 12.0) -> Dict[str, Any]:
    try:
        client_timeout = httpx.Timeout(timeout, connect=min(4.0, timeout))
        with httpx.Client(timeout=client_timeout) as client:
            resp = client.get(url, headers=headers)
        data: Any
        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text}
        return {"ok": resp.is_success, "status": resp.status_code, "data": data, "error": None}
    except Exception as ex:
        return {"ok": False, "status": None, "data": None, "error": str(ex)}


def safe_post_json(url: str, headers: Dict[str, str], timeout: float = 180.0) -> Dict[str, Any]:
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers)
        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text}
        return {"ok": resp.is_success, "status": resp.status_code, "data": data, "error": None}
    except Exception as ex:
        return {"ok": False, "status": None, "data": None, "error": str(ex)}


st.title("🎙️ VoiceCloningService — Troubleshooting & API Workbench")
st.caption(
    "Inspect live FastAPI health, FFmpeg & memory diagnostics, test speaker-reference synthesis, "
    "and verify integration settings for WeightGoalAdminApp."
)

with st.sidebar:
    st.header("Connection Settings")
    target_mode = st.radio(
        "Target Endpoint",
        options=["Backend API (Default)", "Custom / Render URL"],
        index=0,
    )
    if target_mode == "Backend API (Default)":
        api_base_url = st.text_input("FastAPI Base URL", value=DEFAULT_API_URL).strip().rstrip("/")
    else:
        placeholder_url = DEFAULT_PUBLIC_URL or "https://<your-service>.onrender.com"
        api_base_url = st.text_input("Remote / Custom URL", value=placeholder_url).strip().rstrip("/")

    api_key = st.text_input(
        "X-Voice-Api-Key (optional)",
        value="",
        type="password",
        help="Required only if VOICE_API_KEY is configured on the FastAPI / Render container.",
    )
    timeout_sec = st.slider("Request Timeout (seconds)", min_value=10, max_value=300, value=180, step=10)

    st.divider()
    st.markdown("**Quick Actions**")
    refresh_clicked = st.button("🔄 Refresh Health & Diagnostics", use_container_width=True)
    preload_clicked = st.button("⚡ Preload TTS Model", use_container_width=True)
    clear_cache_clicked = st.button("🧹 Clear Temp Speaker Cache", use_container_width=True)

headers = build_headers(api_key)

if preload_clicked:
    with st.spinner("Loading TTS model into memory (cold load can take 10–40s on CPU)..."):
        preload_res = safe_post_json(f"{api_base_url}/preload", headers=headers, timeout=float(timeout_sec))
    if preload_res["ok"]:
        st.success(f"Model loaded in {preload_res['data'].get('elapsedMs')} ms.")
    else:
        st.error(f"Preload failed (HTTP {preload_res['status']}): {preload_res['error'] or preload_res['data']}")

if clear_cache_clicked:
    clear_res = safe_post_json(f"{api_base_url}/cache/clear", headers=headers, timeout=15.0)
    if clear_res["ok"]:
        st.info(f"Cleared temp cache ({clear_res['data'].get('removedFiles', 0)} file(s) removed).")
    else:
        st.error(f"Cache clear failed (HTTP {clear_res['status']}): {clear_res['error'] or clear_res['data']}")

# Fetch health first; skip /diagnostics if /health is unreachable
health_res = safe_get_json(f"{api_base_url}/health", headers=headers, timeout=12.0)
if health_res["ok"]:
    diag_res = safe_get_json(f"{api_base_url}/diagnostics", headers=headers, timeout=12.0)
else:
    diag_res = {"ok": False, "status": None, "data": None, "error": "Skipped because /health is unreachable."}

tab_health, tab_synth, tab_integrate = st.tabs(
    ["🩺 Health & Diagnostics", "🔊 Synthesize & Test Audio", "🔗 Web App & Cloud Integration"]
)

with tab_health:
    if not health_res["ok"]:
        st.error(
            f"Cannot reach FastAPI `/health` at `{api_base_url}` — "
            f"{health_res['error'] or health_res['data']}"
        )
        st.markdown(
            """
            **Troubleshooting checklist:**
            - Locally: verify FastAPI is running (`.\run.ps1` starts `http://127.0.0.1:8005`).
            - On Render: wait ~30s if the container just booted, and confirm Health Check Path is `/health`.
            """
        )
    else:
        h = health_res["data"] or {}
        d = (diag_res["data"] or {}) if diag_res["ok"] else {}

        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("API Status", "Online" if h.get("status") == "ok" else "Error")
        col2.metric("Engine", str(h.get("engine", "coqui")).upper())
        col3.metric("Model Loaded", "Yes" if h.get("loaded") else "Loading / Cold")
        col4.metric("Device", str(h.get("device", "unknown")).upper())
        mem_mb = d.get("memoryRssMb")
        col5.metric("Memory RSS", f"{mem_mb} MB" if mem_mb is not None else "N/A")

        if h.get("authRequired") and not h.get("authValid"):
            st.warning(
                "This container enforces `VOICE_API_KEY`, and the sidebar `X-Voice-Api-Key` does not match yet. "
                "`/health` stays `200 OK` for Render probes, while `/diagnostics` and `/synthesize` require the valid key."
            )
        elif h.get("authRequired") and h.get("authValid"):
            st.success("API Key authentication verified (`authValid = true`).")
        else:
            st.info("No `VOICE_API_KEY` set on this instance (open mode).")

        if diag_res["ok"]:
            c1, c2 = st.columns(2)
            with c1:
                st.subheader("Runtime Details")
                st.json(
                    {
                        "engine": d.get("engine"),
                        "engineSetting": d.get("engineSetting"),
                        "model": d.get("model"),
                        "pythonVersion": d.get("pythonVersion"),
                        "torchVersion": d.get("torchVersion"),
                        "cudaAvailable": d.get("cudaAvailable"),
                        "edgeTtsAvailable": d.get("edgeTtsAvailable"),
                        "uptimeSeconds": d.get("uptimeSeconds"),
                    }
                )
            with c2:
                st.subheader("FFmpeg & Cache State")
                ffmpeg_ok = bool(d.get("ffmpegAvailable"))
                if ffmpeg_ok:
                    st.success(f"FFmpeg available at `{d.get('ffmpegBin')}`")
                else:
                    st.error(f"FFmpeg NOT detected (`{d.get('ffmpegBin')}`). Non-WAV uploads (.mp3/.m4a) will fail.")
                st.json(
                    {
                        "cacheDir": d.get("cacheDir"),
                        "cachedFilesCount": d.get("cachedFilesCount"),
                        "speakerWavCacheEntries": d.get("speakerWavCacheEntries"),
                        "latentsCacheEntries": d.get("latentsCacheEntries"),
                    }
                )
        else:
            st.warning(
                f"`/diagnostics` returned HTTP {diag_res['status']}: {diag_res['error'] or diag_res['data']}"
            )

with tab_synth:
    st.subheader("Speaker Reference Audio")
    source_choice = st.radio(
        "Choose input audio source",
        options=["Upload Voice Recording", "Use Built-in Synthetic Sample WAV (Pipeline Check)"],
        horizontal=True,
    )

    speaker_bytes: Optional[bytes] = None
    speaker_filename = "speaker.wav"
    speaker_mime = "audio/wav"

    if source_choice == "Upload Voice Recording":
        uploaded = st.file_uploader(
            "Upload reference voice clip (.wav, .mp3, .m4a, .ogg, .aac, .webm)",
            type=["wav", "mp3", "m4a", "ogg", "aac", "webm"],
        )
        if uploaded is not None:
            speaker_bytes = uploaded.getvalue()
            speaker_filename = uploaded.name
            speaker_mime = uploaded.type or "application/octet-stream"
    else:
        speaker_bytes = generate_test_wav_bytes()
        speaker_filename = "synthetic_test_tone.wav"
        speaker_mime = "audio/wav"
        st.caption("Using a 2-second synthetic WAV tone to verify FFmpeg, model inference, and HTTP response without uploading a file.")

    if speaker_bytes:
        st.audio(speaker_bytes)
        st.caption(f"Selected file: `{speaker_filename}` ({len(speaker_bytes):,} bytes, `{speaker_mime}`)")

    st.subheader("Synthesis Parameters")
    text_input = st.text_area("Text to Read Aloud", value=DEFAULT_SAMPLE_TEXT, height=110)
    p1, p2 = st.columns(2)
    with p1:
        language = st.selectbox("Language", options=["en", "fr", "pt", "es", "de", "it"], index=0)
    with p2:
        speed = st.slider("Speed Rate", min_value=0.5, max_value=2.0, value=1.0, step=0.05)

    if st.button("▶️ Synthesize via `/synthesize` API", type="primary", disabled=(speaker_bytes is None)):
        if not text_input.strip():
            st.warning("Enter some text to synthesize.")
        elif speaker_bytes is not None:
            import time

            t0 = time.perf_counter()
            with st.spinner(f"Calling POST {api_base_url}/synthesize ..."):
                try:
                    with httpx.Client(timeout=float(timeout_sec)) as client:
                        resp = client.post(
                            f"{api_base_url}/synthesize",
                            headers=headers,
                            data={
                                "text": text_input.strip(),
                                "language": language,
                                "speed": f"{speed:.2f}",
                            },
                            files={"speaker_audio": (speaker_filename, speaker_bytes, speaker_mime)},
                        )
                    roundtrip_ms = int(round((time.perf_counter() - t0) * 1000.0))
                    if resp.is_success:
                        wav_out = resp.content
                        wav_meta = inspect_wav_bytes(wav_out)
                        server_ms = resp.headers.get("X-Synthesis-Ms", "n/a")
                        st.success(
                            f"Synthesis succeeded! Server inference: `{server_ms} ms` | Total HTTP round-trip: `{roundtrip_ms} ms` | Output size: `{len(wav_out):,} bytes`"
                        )
                        if wav_meta:
                            st.caption(
                                f"Output WAV: {wav_meta.get('durationSec')}s @ {wav_meta.get('sampleRate')} Hz ({wav_meta.get('channels')} ch)"
                            )
                        st.audio(wav_out, format="audio/wav")
                        st.download_button(
                            "⬇️ Download Synthesized WAV",
                            data=wav_out,
                            file_name="synthesized_output.wav",
                            mime="audio/wav",
                        )
                    else:
                        st.error(f"HTTP {resp.status_code} from `/synthesize`: {resp.text}")
                except Exception as ex:
                    st.error(f"Request failed: {ex}")

with tab_integrate:
    public_url_for_config = (
        DEFAULT_PUBLIC_URL
        if target_mode == "Backend API (Default)" and DEFAULT_PUBLIC_URL
        else (api_base_url if api_base_url.startswith("http") else "https://<your-service>.onrender.com")
    )
    st.subheader("WeightGoalAdminApp `appsettings.Production.json`")
    st.caption("Paste your deployed Render Free URL (`https://<your-service>.onrender.com`) into `ServiceUrl` (and `VOICE_API_KEY` into `ApiKey` if configured):")
    config_snippet = {
        "VoiceCloning": {
            "Provider": "Auto",
            "ElevenLabsApiKey": "",
            "ElevenLabsModelId": "eleven_multilingual_v2",
            "ServiceUrl": public_url_for_config,
            "ApiKey": "<your-VOICE_API_KEY-if-set>",
            "TimeoutSeconds": 180,
            "AutoStartLocalService": False,
        }
    }
    st.code(json.dumps(config_snippet, indent=2), language="json")

    st.subheader("Quick `curl` Test Command")
    st.code(
        f'curl -s "{public_url_for_config}/health"\n'
        f'curl -X POST "{public_url_for_config}/synthesize" \\\n'
        f'  -H "X-Voice-Api-Key: <your-VOICE_API_KEY>" \\\n'
        f'  -F "text=Hello from Render VoiceCloningService" \\\n'
        f'  -F "language=en" \\\n'
        f'  -F "speed=1.0" \\\n'
        f'  -F "speaker_audio=@sample.wav" --output test.wav',
        language="bash",
    )

    with st.expander("Raw `/health` & `/diagnostics` JSON"):
        st.write("**Health response:**", health_res)
        st.write("**Diagnostics response:**", diag_res)
