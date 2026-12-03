{
  lib,
  appimageTools,
  fetchurl,
  makeDesktopItem,
  symlinkJoin,
}:
let
  version = "3.32.25";
  src = fetchurl {
    url = "https://downloads.cursor.com/production/d3b7354f6e7809088c6623719f50cfbdf33a048f/linux/x64/Cursor-${version}-x86_64.AppImage";
    sha256 = "1c2a6x1rfvaprxfzgbvlawsrhiqdjzgar15qd6cppjicm4y1438i";
  };
  app = appimageTools.wrapType2 {
    pname = "cursor";
    inherit version src;
  };
  extracted = appimageTools.extract {
    pname = "cursor";
    inherit version src;
  };
  desktopItem = makeDesktopItem {
    name = "cursor";
    exec = "cursor %F";
    icon = "co.anysphere.cursor";
    desktopName = "Cursor";
    comment = "AI-first code editor";
    genericName = "Text Editor";
    categories = [
      "Development"
      "IDE"
      "TextEditor"
    ];
    mimeTypes = [ "application/x-cursor-workspace" ];
    startupWMClass = "Cursor";
  };
in
symlinkJoin {
  name = "cursor-${version}";
  paths = [
    app
    desktopItem
  ];
  postBuild = ''
    mkdir -p "$out/share/pixmaps"
    ln -s "${extracted}/usr/share/pixmaps/co.anysphere.cursor.png" "$out/share/pixmaps/co.anysphere.cursor.png"
  '';
  meta = {
    description = "AI-first code editor";
    homepage = "https://cursor.com";
    license = lib.licenses.unfree;
    mainProgram = "cursor";
    platforms = [ "x86_64-linux" ];
  };
}
