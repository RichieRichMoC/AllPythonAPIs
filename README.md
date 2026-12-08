# VoiceCloningService (FastAPI + Streamlit Troubleshooting UI)

Standalone Python voice-cloning API (`Coqui YourTTS` on CPU / `XTTS-v2` on GPU) with a built-in **Streamlit Troubleshooting & Testing UI**.

Takes any uploaded voice recording (e.g., from `wg_voice_profiles` in `WeightGoalAdminApp` or uploaded directly in the Streamlit workbench) as a speaker reference template and synthesizes arbitrary text in that voice.

## Endpoints & UI Routes
- **Streamlit Troubleshooting UI**
  - Local standalone: `http://127.0.0.1:8501` (`.\run_ui.ps1`)
  - Docker / Render container: `/` redirects to `/ui/` (proxied by Nginx with WebSockets)
- **FastAPI REST API** (integrated with `WeightGoalAdminApp` / `VoiceCloningClient`)
  - `GET /health` — Health check (always returns `200 OK`; reports `model`, `device`, `loaded`, `authRequired`, `authValid`)
  - `GET /diagnostics` — Runtime diagnostics (FFmpeg status, PyTorch version, memory RSS, cache stats)
  - `POST /preload` — Eagerly load TTS model into memory
  - `POST /cache/clear` — Clear cached speaker reference WAVs/latents
  - `POST /synthesize` — Multipart form (`text`, `language`, `speed`, `speaker_audio`) returning `audio/wav` (`X-Synthesis-Ms` header)

## Local Setup & Run (Windows)
1. **Prerequisites**: Python 3.10 or 3.11 (64-bit) and `ffmpeg`.
2. **Initialize & install dependencies**:
   ```powershell
   .\setup.ps1
   ```
3. **Run FastAPI + Streamlit Troubleshooting UI together**:
   ```powershell
   .\run_ui.ps1
   ```
   - Open `http://127.0.0.1:8501` for the Streamlit UI.
   - FastAPI runs on `http://127.0.0.1:8005` for `WeightGoalAdminApp`.
4. **Run API only**:
   ```powershell
   .\run.ps1
   ```

## Publish Standalone to GitHub (`AllPythonAPIs`)
This folder is a self-contained project with its own `.gitignore`, `Dockerfile`, and `render.yaml`:
```powershell
.\publish_github.ps1
```
Default remote target: `https://github.com/RichieRichMoC/AllPythonAPIs.git` (branch `main`).

## Deploy to Render
1. Push this project to `https://github.com/RichieRichMoC/AllPythonAPIs`.
2. In Render Dashboard, create a **Blueprint** (auto-detects `render.yaml`) or **New + -> Web Service** with:
   - **Runtime**: `Docker` (`Dockerfile` builds CPU PyTorch, pre-downloads `YourTTS`, runs FastAPI + Streamlit + Nginx on `$PORT`)
   - **Health Check Path**: `/health`
   - **Plan**: **Standard (2 GB RAM)** recommended (`YourTTS` + PyTorch uses ~1.9 GB committed memory on CPU; 512 MB plans may hit OOM errors during inference)
   - **Environment Variables**: `COQUI_TOS_AGREED=1`, `HF_HUB_DISABLE_XET=1`, `VOICE_CLONE_MODEL=tts_models/multilingual/multi-dataset/your_tts`, `VOICE_API_KEY=<secret>`
3. Once deployed:
   - Visit `https://<your-service>.onrender.com/ui/` to open the Streamlit Troubleshooting UI online.
   - Configure `WeightGoalAdminApp/appsettings.Production.json`:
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
   - Re-publish `WeightGoalAdminApp` to Site4Now.
