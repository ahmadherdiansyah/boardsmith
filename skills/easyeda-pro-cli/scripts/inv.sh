#!/bin/bash
# Run an EasyEDA Pro editor script in a live session.
# usage: inv.sh file.js ['{"json":"args"}'] [timeout_ms]
# Session id: $EASYEDA_SESSION, else ./.easyeda_session, else the only "alive" session in `EasyEDA-Pro session list`.
# Inside the script the args are __CLI__.args; whatever the script returns is printed as {"ok":true,"value":...}.
E=${EASYEDA_BIN:-/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro}
S=${EASYEDA_SESSION:-}
[ -z "$S" ] && [ -f .easyeda_session ] && S=$(cat .easyeda_session)
if [ -z "$S" ]; then
  S=$("$E" session list | python3 -c 'import json,sys; a=[s for s in json.load(sys.stdin)["value"] if s["status"]=="alive"]; print(a[0]["sessionId"] if len(a)==1 else "")')
  [ -z "$S" ] && { echo 'inv.sh: no session; set EASYEDA_SESSION (see: EasyEDA-Pro session list)' >&2; exit 2; }
fi
if [ -n "$2" ]; then "$E" invoke --session "$S" --code-file "$1" --args "$2" --timeout "${3:-120000}"
else "$E" invoke --session "$S" --code-file "$1" --timeout "${3:-120000}"; fi
