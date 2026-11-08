# oyga-gaga (bore media api)
Image-rendering API for bore. Serves POST /quote and POST /caption,
ported from heist-v3. Deployed to Vercel.

## Local dev
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn api.index:app --reload --port 8000

## Deploy
vercel --prod

## Endpoints
- GET  /healthz  — readiness probe
- POST /quote    — JSON: {avatar_url, content, display_name, username}
- POST /caption  — multipart: image=file, caption=text, togif=false

## Response contract
200 → raw PNG bytes (or GIF if togif=true)
4xx/5xx → plain text error message
