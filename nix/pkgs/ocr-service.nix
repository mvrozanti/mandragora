{ pkgs }:

pkgs.writers.writePython3Bin "ocr-service" {
  libraries = [ ];
  doCheck = false;
} (builtins.readFile ../../.local/bin/ocr-service.py)
