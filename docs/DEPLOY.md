# Deployment: career-intelligence

Local dashboard (`GET /`, `/api/summary.json`, `/healthz`). The image contains **no personal data** — `config.json`, `data/deadlines.json` and `output/` are excluded by `.dockerignore` and the example config is used, so a public deploy shows sample state only. Keep it that way: never deploy a build containing real personal data to a public free host. Detail: `docs/DEPLOY_FREE.md`.

## Run it

```bash
docker build -t career-intelligence .
docker run --rm -p 8765:8765 career-intelligence
# or: docker compose up --build
python scripts/health_check.py --url http://127.0.0.1:8765/healthz
```

Configuration is by environment variable only — see `.env.example` for the
names this project actually reads (blank values, no secrets). Real values go
in the host's environment settings or GitHub Actions secrets, never in git,
an image, or a committed config file.

## Host suitability

| Host | Fit | Notes |
| --- | --- | --- |
| Render / Fly.io / Railway / HF Spaces | Deliberately no root config | Public deploy is intentionally not one click away for private data (enforced by `tests/test_deploy_config.py`). The example in `deploy/examples/` fits only a sample-data demo behind authentication + TLS |
| Vercel / Netlify / Cloudflare Pages / GitHub Pages | Static only | No long-lived Python server; only a future frontend/docs site. Examples in `deploy/examples/` — deliberately no root `vercel.json`/`netlify.toml` |
| Local Docker / Compose | Yes | `Dockerfile` + `docker-compose.yml` |

CI (`.github/workflows/ci.yml`) tests on push and pull request with read-only
permissions; deployment is deliberately not automatic — a green test run
should not silently publish anything. Prefer the host's own Git integration
over storing deploy tokens in Actions.

## Free-tier limits (truthful, December 2026; providers change these)

Re-check the provider's current pricing/limits page before relying on a number.
No free tier gives backups, an uptime guarantee, or support.

- **Render (free web service):** spins down after ~15 minutes without inbound
  traffic and takes about a minute to wake; filesystem is ephemeral (files and
  in-memory state are lost on spin-down/restart/redeploy); free instance hours
  are capped per workspace per month. https://render.com/docs/faq
- **Vercel (Hobby):** personal, non-commercial use only; monthly
  transfer/request/function allowances apply and exceeding them pauses the
  feature rather than billing you. Serverless/static hosting — it does not run
  a long-lived Python server process from this repo as-is.
- **Netlify (free):** usage is metered in credits (deploys, bandwidth and
  requests draw from one pool); when credits run out, sites pause until the
  next cycle. Static/serverless hosting, same caveat as Vercel.
- **Cloudflare Pages (free):** static asset requests are free and unmetered;
  limits sit on builds per month, files per site, max file size, and any
  server-side Functions usage. Static hosting, same caveat as Vercel.
- **GitHub Pages (free):** static HTML/CSS/JS only — no server code, no
  database, no secrets. Fits a future docs/demo site, not a backend.
- **Hugging Face Spaces (free CPU):** can run a Docker Space, but free Spaces
  sleep when idle, have limited CPU/RAM, and are public by default; private
  Spaces and GPUs are paid. Never put personal data or keys in a public Space.
- **Fly.io / Railway:** configs are provided for portability, but neither is a
  permanent free tier — Fly.io is pay-as-you-go after any trial, and Railway
  runs on trial credit and then a paid plan. Expect a bill if left running.
- **GitHub Actions:** standard runners are free for public repositories;
  private repos have a monthly minutes allowance. Never print secrets in logs.
