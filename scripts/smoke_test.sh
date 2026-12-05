#!/usr/bin/env bash
set -euo pipefail
python -m compileall -q polo
python -m pytest
