#!/bin/bash
# Editor of extra_model_paths.yaml (use models from other folders)
# AcademiaSD - https://www.youtube.com/@Academia_SD
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
exec /bin/bash _tools/start.sh edit paths "$@"
