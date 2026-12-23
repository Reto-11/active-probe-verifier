#!/bin/bash
# sandbox.sh TREE VENV PYTHONPATH TIMEOUT WORKDIR ARGS...
# Runs VENV's python with ARGS in namespaces of its own: no network but
# loopback, the tree, the venv and the system read-only, a private /tmp, and
# nothing else of the host visible (no home, no benchmark files, no answer key).
# WORKDIR is copied to /tmp/work. Needs Linux with user namespaces; no root.
set -e
export SBX_UP='import fcntl,socket,struct
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
fcntl.ioctl(s,0x8914,struct.pack("16sH14x",b"lo",0x49))'
exec unshare -r -n -m -p -i -u -f --kill-child bash -c '
set -e
/usr/bin/python3 -c "$SBX_UP"
R=/mnt; mount -t tmpfs tmpfs $R
mkdir -p $R/tree $R/venv $R/tmp/work $R/proc $R/dev $R/etc
for d in usr lib lib64 bin; do [ -e /$d ] || continue; mkdir -p $R/$d; mount --bind /$d $R/$d; mount -o remount,bind,ro $R/$d; done
mount --bind "$1" $R/tree; mount -o remount,bind,ro $R/tree
mount --bind "$2" $R/venv; mount -o remount,bind,ro $R/venv
# an interpreter that lives outside /usr (one uv downloaded, say) is mounted at the path
# the venv links to and at its real path
for L in "$(readlink "$2/bin/python")" "$(readlink -f "$2/bin/python")"; do
  P=${L%/bin/*}
  case "$P" in /usr|"") ;; /*) [ -e "$R$P/bin" ] || { mkdir -p "$R$P"; mount --bind "$P" "$R$P"; mount -o remount,bind,ro "$R$P"; } ;; esac
done
cp -r "$5"/. $R/tmp/work/
printf "127.0.0.1 localhost\n" > $R/etc/hosts
for f in protocols services passwd; do [ -e /etc/$f ] && cp /etc/$f $R/etc/; done
mount -t proc proc $R/proc
for n in null zero urandom random; do touch $R/dev/$n; mount --bind /dev/$n $R/dev/$n; done
cd $R; mkdir old; pivot_root . old; cd /; umount -l /old; rmdir /old
ulimit -v 6000000 -f 400000
PP=$3; T=$4; shift 5
cd /tmp/work
exec env -i PATH=/usr/bin:/bin HOME=/tmp LANG=C.UTF-8 PYTHONPATH="$PP" PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 timeout -k 1 "$T" /venv/bin/python "$@"
' _ "$@"
