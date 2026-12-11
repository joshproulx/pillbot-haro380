#!/bin/zsh
# Move finished time-lapse frames from the Jetson to this Mac, then remove them from the Jetson.
J="${JETSON_CMD:?set JETSON_CMD to the script that runs a command on the Jetson}"
D="${TIMELAPSE_DIR:?set TIMELAPSE_DIR to the folder that receives the frames}"
mkdir -p "$D"
"$J" 'cd ~/bench/timelapse && find . -name "*.jpg" -mmin +1 | sort > $HOME/bench/tl.list && tar -cf - -T $HOME/bench/tl.list' 2>/dev/null | tar -xf - -C "$D" || exit 1
# remove from the Jetson only the files that arrived here
"$J" 'cat $HOME/bench/tl.list' 2>/dev/null | while read f; do [ -s "$D/$f" ] && echo "$f"; done > "$D/.arrived"
"$J" 'cd ~/bench/timelapse && xargs -r rm -f --' < "$D/.arrived" 2>/dev/null
echo "$(date +%H:%M:%S) moved $(wc -l < "$D/.arrived" | tr -d ' ') frames; total here $(du -sh "$D" | cut -f1)"
