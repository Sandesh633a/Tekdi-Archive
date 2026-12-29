#!/usr/bin/env sh
set -eu

echo "1/4 Building React + Vite + Tailwind frontend..."
(
  cd frontend
  if [ ! -d "node_modules" ]; then
    echo "    Installing frontend dependencies..."
    npm install
  fi
  npm run build
)

echo "2/4 Generating multi-format sample corpus..."
python sample_data/generate_sample_docs.py

echo "3/4 Indexing sample corpus & running evaluation harness..."
python -m app.eval.run_eval --use-live-db

echo "4/4 Starting FastAPI (React UI + API + Streamable HTTP MCP) at http://127.0.0.1:8000 ..."
exec uvicorn app.api.main:app --host 0.0.0.0 --port 8000
