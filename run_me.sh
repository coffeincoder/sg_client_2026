#!/bin/bash

set -e

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
chmod +x "$SCRIPT_DIR/sh/init1.sh"
exec "$SCRIPT_DIR/sh/init1.sh"
