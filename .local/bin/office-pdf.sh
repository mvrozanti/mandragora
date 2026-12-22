#!/usr/bin/env bash
# office-pdf IN OUTDIR: writes OUTDIR/<name of IN>.pdf.
# The input may come from a stranger (share.mvr.ac), so LibreOffice sees no
# network, no home and nothing writable but OUTDIR, and its memory is counted in
# a scope of its own instead of in the bridge's 512 MB.
in=$(realpath -- "$1")
out=$(realpath -- "$2")

exec systemd-run --user --pipe --wait --collect --quiet \
  -p MemoryMax=2G -p MemorySwapMax=0 -p OOMScoreAdjust=500 -p RuntimeMaxSec=90 -p Nice=5 \
  -- "$OFFICE_PDF_BWRAP" \
  --unshare-all --die-with-parent --new-session --clearenv \
  --ro-bind /nix/store /nix/store --ro-bind /etc/fonts /etc/fonts \
  --ro-bind-try /run/current-system/sw/share /run/current-system/sw/share \
  --proc /proc --dev /dev --tmpfs /tmp --dir /tmp/home \
  --setenv HOME /tmp/home --setenv PATH "$OFFICE_PDF_PATH" --setenv LANG C.UTF-8 \
  --ro-bind "$in" "/tmp/in/$(basename -- "$in")" --bind "$out" /tmp/out \
  "$OFFICE_PDF_SOFFICE" -env:UserInstallation=file:///tmp/home/profile --headless --norestore --nolockcheck --convert-to pdf --outdir /tmp/out "/tmp/in/$(basename -- "$in")"
