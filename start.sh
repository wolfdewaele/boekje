#!/usr/bin/env bash
# Starts Boekje. Double-click Start.command on a Mac, or run this file on Linux.

cd "$(dirname "$0")" || exit 1

url="http://127.0.0.1:5057"

find_python() {
  if command -v python3 >/dev/null 2>&1; then
    echo python3
    return
  fi
  if command -v python >/dev/null 2>&1; then
    echo python
    return
  fi
  return 1
}

if ! py=$(find_python); then
  echo
  echo "Python is not installed yet. That is a free program Boekje needs."
  echo
  echo "1. Open this page:  https://www.python.org/downloads/"
  echo "2. Click the big download button and install Python."
  echo "3. Run this file again."
  echo
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "https://www.python.org/downloads/" >/dev/null 2>&1 || true
  elif command -v open >/dev/null 2>&1; then
    open "https://www.python.org/downloads/" || true
  fi
  echo "Press Enter to close this window."
  read -r
  exit 1
fi

if [ ! -d .venv ]; then
  echo "First-time setup. This can take a minute. Leave this window open..."
  if ! "$py" -m venv .venv; then
    echo
    echo "Could not prepare Boekje. Install Python from https://www.python.org/downloads/ and try again."
    echo "Press Enter to close this window."
    read -r
    exit 1
  fi
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Checking the bits Boekje needs (needs internet the first time)..."
if ! python -m pip install -q --upgrade pip; then
  echo "Could not update the installer. Check your internet and try again."
  echo "Press Enter to close this window."
  read -r
  exit 1
fi
if ! python -m pip install -q -r requirements.txt; then
  echo "Could not download what Boekje needs. Check your internet and try again."
  echo "Press Enter to close this window."
  read -r
  exit 1
fi

(
  sleep 2
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$url" >/dev/null 2>&1 || true
  elif command -v open >/dev/null 2>&1; then
    open "$url" || true
  fi
) &

echo
echo "Boekje is starting. Your browser should open in a moment."
echo "If it does not, type this in the browser address bar:"
echo "    $url"
echo
echo "Keep this window open while you use Boekje."
echo "When you are finished, close this window."
echo

python app.py
status=$?

echo
if [ "$status" -ne 0 ]; then
  echo "Boekje could not start. If you already started it, just open:  $url"
fi
echo "Press Enter to close this window."
read -r
exit "$status"
