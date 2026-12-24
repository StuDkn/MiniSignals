#!/bin/sh
# Start the Traffic Model palette for a CADCraft running with --control 7979
cd "$(dirname "$0")" && exec python3 TrafficModel.py "$@"
