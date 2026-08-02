#!/bin/bash
# Wrapper script for cron execution
# Activates virtual environment and runs the snapshot script


cd /home/jkozik/projects/ringcam

# Load environment variables
set -a
source .env
set +a

source venv/bin/activate
python ring_snapshot.py >> logs/cron.log 2>&1

