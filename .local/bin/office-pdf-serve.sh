#!/usr/bin/env bash
# stdin: a file name, a newline, the document. stdout: the PDF, or nothing.
# The input may come from a stranger (share.mvr.ac), so LibreOffice sees no
# network, no home and nothing writable but its output folder; the unit around
# this script counts its memory apart from the bridge's 512 MB.
IFS= read -r name
case "$name" in "" | */* | .*) exit 1 ;; esac
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/in" "$work/out"
cat > "$work/in/$name"
"$OFFICE_PDF_BWRAP" \
  --unshare-all --die-with-parent --new-session --clearenv \
  --ro-bind /nix/store /nix/store --ro-bind /etc/fonts /etc/fonts \
  --ro-bind-try /run/current-system/sw/share /run/current-system/sw/share \
  --proc /proc --dev /dev --tmpfs /tmp --dir /tmp/home \
  --setenv HOME /tmp/home --setenv PATH "$OFFICE_PDF_PATH" --setenv LANG C.UTF-8 \
  --ro-bind "$work/in" /tmp/in --bind "$work/out" /tmp/out \
  "$OFFICE_PDF_SOFFICE" -env:UserInstallation=file:///tmp/home/profile --headless --norestore --nolockcheck --convert-to pdf --outdir /tmp/out "/tmp/in/$name" >/dev/null 2>&1 </dev/null || true # its launcher exits 1 after a good conversion
made="$work/out/${name%.*}.pdf"
[ -f "$made" ] && [ ! -L "$made" ] && cat -- "$made"
