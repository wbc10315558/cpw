#!/usr/bin/env bash
# List only public SSH keys on the cloud server (never print private keys).
echo "== /root/.ssh listings =="
ls -la /root/.ssh 2>&1 | sed -E 's/(id_[a-z0-9_]+)([^ ]*)/\1\2/g'
echo "== public keys =="
found=0
for f in /root/.ssh/*.pub; do
  [ -f "$f" ] || continue
  found=1
  echo "-- $f --"
  cat "$f"
  ssh-keygen -lf "$f" 2>&1 || true
done
if [ "$found" -eq 0 ]; then echo "NO_PUBLIC_KEY_FOUND"; fi
echo "== git/ssh config (host aliases only, no secrets) =="
ls -la /root/.gitconfig /root/.ssh/config 2>&1 || true
[ -f /root/.ssh/config ] && grep -E '^(Host|HostName|User|IdentityFile)' /root/.ssh/config || true
