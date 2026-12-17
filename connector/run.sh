#!/bin/sh
# Start the local connector (no public tunnel).
cd "$(dirname "$0")/.." && exec .venv/bin/python connector/server.py
