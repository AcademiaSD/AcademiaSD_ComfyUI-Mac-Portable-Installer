#!/bin/bash
# Updates ComfyUI
# AcademiaSD - https://www.youtube.com/@Academia_SD
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
exec /bin/bash _tools/start.sh update "$@"
