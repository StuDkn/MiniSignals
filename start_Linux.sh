#!/bin/sh
# Start the Mini Signals ribbon for a CADCraft running with --control 7979
cd "$(dirname "$0")/CADCraft" && exec python3 MiniSignalsRibbon.py "$@"
