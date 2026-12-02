{
  runCommand,
  fetchFirefoxAddon,
}:

let
  addonId = "tridactyl.vim@cmcaine.co.uk";
  version = "1.25.1";
  xpi = fetchFirefoxAddon {
    name = "tridactyl";
    fixedExtid = addonId;
    url = "https://addons.mozilla.org/firefox/downloads/file/5014416/tridactyl_vim-${version}.xpi";
    sha256 = "722c2c6dfc03d80e48faeb4c3113d330203940483e3fcfc6c1d410e1cc58563e";
  };
in
runCommand "tridactyl-${version}"
  {
    passthru = {
      inherit addonId version;
    };
  }
  ''
    install -D -m 0644 "${xpi}/${addonId}.xpi" \
      "$out/share/mozilla/extensions/{ec8030f7-c20a-464f-9b0e-13a3a9e97384}/${addonId}.xpi"
  ''
// {
  inherit addonId version;
}
