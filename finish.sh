#!/bin/bash
# Overnight finish: remaining main runs, then the defence rerun, then the summary.
cd "$(dirname "$0")"
.venv/bin/python run.py agent >> results/agent_log.txt 2>&1
.venv/bin/python run.py defence >> results/defence_log.txt 2>&1
.venv/bin/python analyze.py > results/analyze_out.txt 2>&1
echo "finished $(date)" >> results/agent_log.txt
