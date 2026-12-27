#!/bin/bash
# Converts or repairs an old ComfyUI (venv or conda)
# AcademiaSD - https://www.youtube.com/@Academia_SD
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
exec /bin/bash _tools/start.sh convert "$@"
