#!/bin/bash
cd /home/user1/disrupt-short
exec /home/user1/disrupt-short/venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8802
