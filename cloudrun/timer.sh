# usage: step NAME cmd... : runs the command and records its wall time
step(){ n=$1; shift; s=$(date +%s); "$@"; r=$?; e=$(date +%s); echo "| $n | $((e-s)) s | exit $r |" | tee -a "$GITHUB_STEP_SUMMARY" "$HOME/times.txt"; return $r; }
