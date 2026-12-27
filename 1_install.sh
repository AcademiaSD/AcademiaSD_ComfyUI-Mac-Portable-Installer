#!/bin/bash
# Installs a portable ComfyUI in this folder
# AcademiaSD - https://www.youtube.com/@Academia_SD
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
exec /bin/bash _tools/start.sh install "$@"
