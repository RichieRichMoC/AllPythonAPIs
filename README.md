# VoiceCloningService (FastAPI + Streamlit Troubleshooting UI)

Standalone Python Speech API with two synthesis engines:
1. **Local / Full Docker (`VOICE_ENGINE=auto` / `coqui`)**: Full **Coqui `YourTTS` / `XTTS-v2`** voice cloning from any uploaded voice recording (`wg_voice_profiles`).
2. **Render Free 512 MB Mode (`VOICE_ENGINE=edge`)**: Lightweight Microsoft neural TTS (`edge-tts` + `ffmpeg`, ~65–85 MB RAM) built cleanly via `Dockerfile.render` so Render's Free (512 MB) web tier runs reliably without out-of-memory errors.

## Endpoints & UI
- **Streamlit Troubleshooting UI** (`streamlit_app.py`)
  - Run locally: `.\run_ui.ps1` (`http://127.0.0.1:8501`)
  - Run online **100% Free**: Deploy `streamlit_app.py` on [Streamlit Community Cloud](https://share.streamlit.io) from `RichieRichMoC/AllPythonAPIs` (`requirements.txt`), then point the sidebar URL at your Render API.
- **FastAPI REST API** (`app.py`, integrated with `WeightGoalAdminApp`)
  - `GET /health` — Health check (`200 OK`; reports `engine`, `model`, `device`, `loaded`, `authRequired`, `authValid`)
  - `GET /diagnostics` — Runtime diagnostics (FFmpeg status, active engine, PyTorch/edge-tts status, RSS memory, cache counts)
  - `POST /preload` — Eagerly warm up engine
  - `POST /cache/clear` — Clear temp speaker cache
  - `POST /synthesize` — Multipart form (`text`, `language`, `speed`, `speaker_audio`) returning audio (`audio/wav` via FFmpeg)

## Local Setup & Run (Windows — Full Voice Cloning)
```powershell
.\setup.ps1     # Installs requirements-local.txt (Coqui YourTTS + PyTorch + Streamlit + edge-tts)
.\run_ui.ps1    # Starts FastAPI (127.0.0.1:8005) + Streamlit UI (127.0.0.1:8501)
```

## Deploy Free on Render (`plan: free`, 512 MB RAM)
1. Push to `https://github.com/RichieRichMoC/AllPythonAPIs` via `.\publish_github.ps1`.
2. In Render Dashboard, click **New +** → **Blueprint** (auto-detects `render.yaml` using `Dockerfile.render`, `plan: free`, `VOICE_ENGINE=edge`, auto-generated `VOICE_API_KEY`, and Health Check Path `/health`), OR create a **Web Service** (`Docker`, Dockerfile Path `Dockerfile.render`, Free plan, env vars `VOICE_ENGINE=edge` & `VOICE_API_KEY`).
3. Once live, copy your `https://<your-service>.onrender.com` URL and `VOICE_API_KEY` into `WeightGoalAdminApp/appsettings.Production.json`:
   ```json
   "VoiceCloning": {
     "Provider": "Auto",
     "ElevenLabsApiKey": "",
     "ElevenLabsModelId": "eleven_multilingual_v2",
     "ServiceUrl": "https://<your-service>.onrender.com",
     "ApiKey": "<your-VOICE_API_KEY>",
     "TimeoutSeconds": 180,
     "AutoStartLocalService": false
   }
   ```
4. Re-publish `WeightGoalAdminApp` to Site4Now using `IISProfile8.pubxml`.

> **Tip for true voice cloning at \$0:** Whenever you upload or edit a voice profile on your local PC (where `YourTTS` runs against the shared SQL database), clicking **Cache** locally saves cloned-voice audio into `wg_voice_synthesized_cache` in SQL Server so Site4Now plays your real cloned voice without calling any external API.

## Deploy Free Troubleshooting UI on Streamlit Community Cloud
1. Sign in at https://share.streamlit.io with GitHub.
2. Click **Create app** → Repository `RichieRichMoC/AllPythonAPIs`, Branch `main`, Main file path `streamlit_app.py`.
3. In the deployed Streamlit sidebar, choose **Custom / Render URL**, paste `https://<your-service>.onrender.com` and your `VOICE_API_KEY`, and inspect `/health`, `/diagnostics`, and `/synthesize` from anywhere.
