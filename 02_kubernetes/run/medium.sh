#!/bin/sh
set -eu
exec python3 "$(dirname "$0")/experiment.py" medium "$@"
