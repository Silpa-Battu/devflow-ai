# Deploy DevFlow AI to the web

- **Backend (FastAPI)** → [Render](https://render.com), Docker, free plan. Auto-deploys on every push to `main`.
- **Dashboard (Next.js)** → [Vercel](https://vercel.com), free plan. Auto-deploys on every push to `main`.

The hosted version runs everything except the local AI model (`AI_ENABLED=false`): rule checks, risk, CI/CD
analysis, release recommendations and instant explanations work online; the AI review and AI explanations
run locally with `devflow check --ai` / `devflow explain`.

## 1. Backend on Render

1. Sign in to Render with GitHub.
2. **New → Blueprint** → select `Silpa-Battu/devflow-ai`. Render reads `render.yaml`.
3. When asked for the values marked `sync: false`:
   - `CORS_ORIGINS`: leave empty for now (set in step 3).
   - `GITHUB_TOKEN`: a fine-grained, read-only token for public repositories (optional, enables CI log analysis).
4. **Apply**. The first build takes a few minutes. Then open `https://<your-service>.onrender.com/health`;
   it should return `{"status":"ok", ...}`.
5. Copy the generated **`DECISION_TOKEN`** (service → Environment). You need it to approve/reject on the site.

## 2. Dashboard on Vercel

1. Sign in to Vercel with GitHub → **Add New → Project** → import `Silpa-Battu/devflow-ai`.
2. **Root Directory**: `frontend`.
3. **Environment Variables**: `NEXT_PUBLIC_API_URL` = `https://<your-service>.onrender.com`.
4. **Deploy**. You get a URL like `https://devflow-ai.vercel.app`.

## 3. Connect them

On Render → your service → **Environment** → set `CORS_ORIGINS` to your Vercel URL
(for example `https://devflow-ai.vercel.app`) → **Save** (Render redeploys).

## Notes

- **Free Render services sleep after 15 minutes idle**; the first request then takes about a minute.
  The dashboard says so if it can't reach the server. Upgrade the service to remove sleeping before
  sharing the link widely.
- **Storage is temporary on the free plan**: imported repos and history are cleared when the service restarts.
- **Public-demo protections** (set in `render.yaml`): AI off, `RATE_LIMIT_PER_HOUR=20` heavy actions per
  visitor, `MAX_REPO_SIZE_MB=300`, decisions need `DECISION_TOKEN`.
