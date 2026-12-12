# SPDX-License-Identifier: Apache-2.0
# Shared by scripts/qnx-sync.sh, qnx-build.sh, qnx-run.sh and qnx-attacker.sh
# (sourced, not run).
#
# The target is reached over SSH as a normal user. Settings (environment):
#   TS_QNX_HOST    SSH host or alias of the QNX 8.0 target    (default qnx-target)
#   TS_SSH_CONFIG  ssh config file to use (ssh -F)             (default: ssh's own)
#   TS_QNX_DIR     work folder, relative to the target user's home (default twinslot)
#   TS_QNX_PATH    PATH for every command on the target
#   TS_SSH         replace "ssh" (the host tests use a stand-in)
# A non-interactive SSH command on QNX starts with a short PATH, so every
# command sets PATH first. Nothing here needs root; see scripts/qnx-run.sh.

TS_QNX_HOST=${TS_QNX_HOST:-qnx-target}
TS_QNX_DIR=${TS_QNX_DIR:-twinslot}
TS_QNX_PATH=${TS_QNX_PATH:-/usr/bin:/usr/sbin:/bin:/sbin:/proc/boot:/system/bin}

case $TS_QNX_DIR in
    "" | /* | *..* | *[!A-Za-z0-9._/-]*)
        echo "TS_QNX_DIR must be a plain folder name under the target home, not '$TS_QNX_DIR'" >&2
        exit 2 ;;
esac

read -r -a TS_SSH_CMD <<< "${TS_SSH:-ssh -o BatchMode=yes}"
if [ -n "${TS_SSH_CONFIG:-}" ]; then
    TS_SSH_CMD+=(-F "$TS_SSH_CONFIG")
fi

# tq_home CMD: run CMD on the target in the user's home folder.
tq_home() {
    "${TS_SSH_CMD[@]}" "$TS_QNX_HOST" "PATH=$TS_QNX_PATH; export PATH; cd \"\$HOME\" && $*"
}

# tq CMD: run CMD on the target inside the work folder.
tq() {
    tq_home "cd '$TS_QNX_DIR' && $*"
}

# tq_require_head: stop unless this is a git checkout whose HEAD is the commit
# qnx-sync.sh copied to the target (src/REVISION). Sets head.
tq_require_head() {
    if ! head=$(git rev-parse HEAD 2> /dev/null); then
        echo "not a git checkout: $(basename "$0") compares the target with HEAD; run scripts/qnx-sync.sh from a clone" >&2
        exit 2
    fi
    local remote
    remote=$(tq 'cat src/REVISION' || true)
    if [ "$remote" != "$head" ]; then
        echo "the target has '${remote:-nothing}', not HEAD $head: run scripts/qnx-sync.sh and qnx-build.sh" >&2
        exit 2
    fi
}
