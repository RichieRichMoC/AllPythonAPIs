---
title: WeightGoals Voice Cloning Service
emoji: 🎙️
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# VoiceCloningService (FastAPI + Streamlit Troubleshooting UI)

Standalone Python voice-cloning API (`Coqui YourTTS` on CPU / `XTTS-v2` on GPU) with a built-in **Streamlit Troubleshooting & Testing UI**.

Takes any uploaded voice recording (e.g., from `wg_voice_profiles` in `WeightGoalAdminApp` or uploaded directly in the Streamlit workbench) as a speaker reference template and synthesizes arbitrary text in that voice.

## Endpoints & UI Routes
- **Streamlit Troubleshooting UI**
  - Local standalone: `http://127.0.0.1:8501` (`.\run_ui.ps1`)
  - Docker / Hugging Face Spaces: `/` redirects to `/ui/` (proxied by Nginx with WebSockets)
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
```powershell
.\publish_github.ps1
```
Default remote target: `https://github.com/RichieRichMoC/AllPythonAPIs.git` (branch `main`).

## Deploy Free with 16 GB RAM on Hugging Face Spaces (Recommended)
Coqui `YourTTS` + PyTorch uses ~789 MB RSS during synthesis, which exceeds Render Free tier's 512 MB limit. **Hugging Face Spaces Free CPU (`2 vCPU`, `16 GB RAM`)** runs this `Dockerfile` completely free with plenty of memory headroom:

1. Create a free account/login at https://huggingface.co/new-space.
2. Fill in:
   - **Space name**: e.g. `weightgoals-voice-cloning`
   - **Space SDK**: **Docker** (choose **Blank** template)
   - **Space hardware**: **CPU basic · 2 vCPU · 16 GB · FREE**
   - **Visibility**: **Public** (so `WeightGoalAdminApp` on IIS can call `/health` and `/synthesize` without an HF user token)
3. Under **Settings -> Variables and secrets**, add a **New secret**:
   - Name: `VOICE_API_KEY`
   - Value: any secret passphrase you choose (protects `/synthesize`, `/diagnostics`, `/preload`, `/cache/clear`).
4. Push `https://github.com/RichieRichMoC/AllPythonAPIs` to your Hugging Face Space Git remote (or sync from GitHub / upload the files, or run `git push https://huggingface.co/spaces/<your-hf-username>/<space-name> main`).
5. Once the Space builds and turns **Running**:
   - Open `https://<your-hf-username>-<space-name>.hf.space/ui/` for the live **Streamlit Troubleshooting UI**.
   - Update `WeightGoalAdminApp/appsettings.Production.json`:
     ```json
     "VoiceCloning": {
       "Provider": "Auto",
       "ElevenLabsApiKey": "",
       "ElevenLabsModelId": "eleven_multilingual_v2",
       "ServiceUrl": "https://<your-hf-username>-<space-name>.hf.space",
       "ApiKey": "<your-VOICE_API_KEY>",
       "TimeoutSeconds": 180,
       "AutoStartLocalService": false
     }
     ```
   - Re-publish `WeightGoalAdminApp` to Site4Now using `IISProfile8.pubxml`.
