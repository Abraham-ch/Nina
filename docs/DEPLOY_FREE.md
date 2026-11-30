# Free deployment (limited coverage)

The full product needs about 3.4 GB of data and 2 GB of RAM, more than the free plans offer. This version fits in
512 MB of RAM with no persistent disk: **Peru, Chile and the Chilecito test case**. The interface says so on every tab,
and the server refuses (HTTP 422) any other place, because answering without data would look like "no fire".

| File | Purpose |
|---|---|
| `scripts/build_lite.py` | Builds `data/lite/nina-lite-data.tar.gz` (~79 MB). Rows unchanged; no accounts or sessions |
| `Dockerfile.lite` | Downloads the package, checks its SHA-256 and builds an image that works on any Docker host (`PORT`) |
| `render.yaml` | Render Blueprint (free plan) |
| `nina/coverage.py` | Coverage limit, enabled with `NINA_LIMITED_COVERAGE=true` |

Measured locally with `docker run --memory=512m --memory-swap=512m --cpus=0.1` (one request at a time): 110–140 MB in
use, 401 MB peak (it includes the file cache), no out-of-memory kills.

## 1. Publish the data package

Data is never committed to git, so it is published as a release asset:

1. Stop the local server and run `.\.venv\Scripts\python.exe scripts/build_lite.py`, or use the package already built.
2. If it was rebuilt, copy the new SHA-256 to `DATA_SHA256` in `Dockerfile.lite`, and commit and push it.
3. On GitHub: **Releases → Draft a new release**, tag `lite-data-v1`, attach `nina-lite-data.tar.gz` and publish. For a
   later package use a new tag (`lite-data-v2`) and update `DATA_URL`.

The package is public. It contains no accounts, but check the licenses of the context layers before publishing it
(`source/context/**/*.json`, `manifest.json` → `auxiliaries`). Its `README.txt` carries the FIRMS citation and warning.

## 2. Deploy on Render

1. Sign in at <https://dashboard.render.com> with GitHub and choose **New → Blueprint**.
2. Select the repository and the `stage` branch. Check that the plan is **Free** before applying.
3. Open the URL Render gives you. Later deploys are manual: **Manual Deploy → Deploy latest commit**.

On another Docker host, build `Dockerfile.lite`. It listens on `PORT` (8000 by default); the health check is
`/api/health`.

## Limits

- Render stops the service after 15 minutes without traffic; the next visit takes about a minute. Free hours and
  bandwidth are limited per month. Without a payment method Render suspends the service instead of charging:
  <https://render.com/docs/free>.
- Accounts, downloads and cached reports are erased on every restart. No account becomes administrator in this mode,
  so imports, synchronization and training are disabled.
- Do not set `ANTHROPIC_API_KEY` if it must cost nothing: Ask NINA then uses its mode without AI.
- The data is a snapshot and does not update by itself.
