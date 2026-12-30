#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
flask db upgrade || flask init-db
flask seed-db || true
