#!/bin/bash
set -euo pipefail
# Create a separate test DTB from a single unpacked stock DTB.
src=$1
out=$2
test ! -e "$out"
node=/emr_hanvon
uart=/serial@fe690000
child=$node
test "$(fdtget "$src" "$node" compatible)" = rockchip,emr_hanvon
test "$(fdtget -t u "$src" "$uart" uart_baud)" = 57600
children=$(fdtget -l "$src" "$uart")
test -z "$children"
test "$(fdtget "$src" "$node" compatible)" = rockchip,emr_hanvon
test "$(fdtget -t u "$src" "$uart" uart_penport)" = 5
test "$(fdtget "$src" "$node" pinctrl-names)" = default
for prop in emr_pwr_en emr_reset; do
    read -r controller line flags extra <<< "$(fdtget -t u "$src" "$node" "$prop")"
    test "$flags" = 0 && test -z "$extra" || exit 1
done
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
cp "$src" "$tmp"

fdtput -t s "$tmp" "$child" compatible hanvon,n10touch-2024-emr
fdtput -t s "$tmp" "$child" pinctrl-names default
copy_cells() {
    local value
    value=$(fdtget -t u "$src" "$node" "$1")
    test -n "$value"
    fdtput -t u "$tmp" "$child" "$2" $value
}
copy_cells pinctrl-0 pinctrl-0
copy_cells emr_pwr_en power-gpios
copy_cells emr_reset reset-gpios
copy_cells emr_int wake-gpios
copy_cells emr_update update-gpios

fdtput -t s "$tmp" "$child" status okay
fdtput -t s "$tmp" "$uart" status okay
for prop in power-gpios reset-gpios update-gpios wake-gpios pinctrl-0; do
    fdtget -t u "$tmp" "$child" "$prop" >/dev/null
done
(set -C; cat "$tmp" > "$out")
