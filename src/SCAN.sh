#!/bin/bash
set -eo pipefail
port="${1:?Укажите TCP-порт Orange}"
[[ "$port" =~ ^[1-9][0-9]{0,4}$ && "$port" -le 65535 ]] || exit 2
subnet="192.168.252.0/24"
nmap -p "$port" --open -oG - "$subnet" | awk '/Up$/{print $2}'
