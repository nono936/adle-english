set -eu

unit=adle-english.service
systemctl restart "$unit"

for attempt in $(seq 1 60); do
    invocation=$(systemctl show "$unit" --property=InvocationID --value)
    if [ -n "$invocation" ] && systemctl is-active --quiet "$unit" &&
        journalctl --quiet --no-pager --output=cat "_SYSTEMD_INVOCATION_ID=$invocation" |
        grep -F 'Logged in as ' >/dev/null; then
        exit 0
    fi
    sleep 2
done

echo "ADLE English did not report a successful Discord login within 120 seconds." >&2
exit 1
