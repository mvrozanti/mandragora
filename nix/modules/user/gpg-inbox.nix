{ lib, pkgs, ... }:

let
  app = ../../hosts/mandragora-vps/compose/gpg/app;

  gpgInbox = pkgs.writers.writePython3Bin "gpg-inbox" {
    flakeIgnore = [ "E501" ];
  } (builtins.readFile ../../../.local/bin/gpg-inbox.py);

  # The same file the image installs, so the test and the site cannot disagree on the version.
  locked = (lib.importJSON (app + "/package-lock.json")).packages."node_modules/openpgp";
  openpgp = pkgs.fetchurl {
    url = locked.resolved;
    hash = locked.integrity;
  };

  tested =
    pkgs.runCommand "gpg-page-test"
      {
        nativeBuildInputs = [
          (pkgs.python3.withPackages (ps: [
            ps.fastapi
            ps.uvicorn
          ]))
          pkgs.nodejs
          pkgs.gnupg
        ];
        GPG_INBOX = lib.getExe gpgInbox;
        GPG_OPENPGP_JS = "package/dist/openpgp.min.js";
        GPG_BROWSER = lib.getExe pkgs.chromium;
        FONTCONFIG_FILE = pkgs.makeFontsConf { fontDirectories = [ pkgs.dejavu_fonts ]; };
      }
      "tar -xzf ${openpgp} && export GPG_OPENPGP_JS=$PWD/$GPG_OPENPGP_JS HOME=$TMPDIR && python3 ${app}/tests/test_gpg.py && touch $out";
in
{
  home.packages = [ gpgInbox ];

  home.extraBuilderCommands = "test -e ${tested}";
}
