#!/usr/bin/env bash
# office-pdf IN OUTDIR: writes OUTDIR/<name of IN>.pdf through office-pdf.socket.
# The caller is sandboxed and may not start units of its own choosing.
in=$1
name=$(basename -- "$in")
{ printf '%s\n' "$name"; cat -- "$in"; } \
  | socat -t95 - "UNIX-CONNECT:$OFFICE_PDF_SOCKET" > "$2/${name%.*}.pdf.part"
[ -s "$2/${name%.*}.pdf.part" ] && mv -- "$2/${name%.*}.pdf.part" "$2/${name%.*}.pdf"
