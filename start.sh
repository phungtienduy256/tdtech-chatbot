#!/usr/bin/env bash
# Chạy cả backend và giao diện. Dừng bằng Ctrl+C.
cd "$(dirname "$0")"
uvicorn app.main:app --port 8000 &
BACK=$!
trap "kill $BACK" EXIT
sleep 2
streamlit run ui/streamlit_app.py --server.port 8501
