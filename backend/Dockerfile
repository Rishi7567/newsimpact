# Light API image (no torch/transformers — fits free tiers).
# Serves the precomputed golden path + live event studies (yfinance/statsmodels).
# Stance recompute needs the model deps and is a local-only operation.
FROM python:3.13-slim

WORKDIR /app

# light deps only
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY newsimpact ./newsimpact
COPY scripts ./scripts
# precomputed results the API serves (committed)
COPY data_out ./data_out

EXPOSE 8000
# honor $PORT if the platform sets it (Render/Railway), else 8000
CMD ["sh", "-c", "uvicorn newsimpact.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
