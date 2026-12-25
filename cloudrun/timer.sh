# usage: step NAME cmd... : runs the command and records its wall time. The logs of a public repository are public, so what the
# command prints goes to keep/build.log, which only leaves for the private storage.
step(){ n=$1; shift; mkdir -p keep; s=$(date +%s); echo "== $n" >> keep/build.log; "$@" >> keep/build.log 2>&1; r=$?; e=$(date +%s); echo "| $n | $((e-s)) s | exit $r |" | tee -a "$GITHUB_STEP_SUMMARY" "$HOME/times.txt"; return $r; }
