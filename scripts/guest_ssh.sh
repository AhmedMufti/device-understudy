#!/usr/bin/env bash
# The managed VM pins the host key from its own mkqnximage directory.
set -eu
opts=(-T -o BatchMode=yes -o ConnectTimeout=10 -p "${SSH_PORT:-2222}")
if [[ -z ${SSH_HOST:-} ]]; then
    opts+=(-o IdentitiesOnly=yes -o StrictHostKeyChecking=yes
           -o "UserKnownHostsFile=${UNDERSTUDY_VM:-$HOME/qimg/device-understudy}/known_hosts"
           -i "${UNDERSTUDY_KEY:-$HOME/.ssh/understudy_gate1}")
fi
exec ssh "${opts[@]}" -- "${SSH_HOST:-root@127.0.0.1}" "$@"
