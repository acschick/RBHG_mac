#!/bin/bash
# Finder opens .command files in Terminal. Resolve paths from this file, not cwd.
cd -- "$(dirname -- "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
python3 local_RBHG.py
result=$?
if [ "$result" -eq 127 ]; then
    echo "Python 3 was not found. Install Python 3 before running RBHG."
fi
echo
read -r -p "Press Return to close this window. "
exit "$result"
