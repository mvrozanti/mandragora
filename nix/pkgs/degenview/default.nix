{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,
  makeWrapper,
  dbus,
  fontconfig,
  libGL,
  libx11,
  libxcb,
  libxcursor,
  libxi,
  libxkbcommon,
  vulkan-loader,
  wayland,
}:

let
  # NEEDED libs are libc/libm/ld (glibc, auto-added by autoPatchelfHook) and
  # libgcc_s (from cc.cc.lib below). Everything else — vulkan/EGL/wayland/xkb/
  # X/fontconfig/dbus — is dlopen'd at runtime, so it has to sit on
  # LD_LIBRARY_PATH rather than RUNPATH.
  runtimeLibs = [
    stdenv.cc.cc.lib
    dbus
    fontconfig
    libGL
    libx11
    libxcb
    libxcursor
    libxi
    libxkbcommon
    vulkan-loader
    wayland
  ];
in
stdenv.mkDerivation (finalAttrs: {
  pname = "degenview";
  version = "0.6.0-rc.58";

  src = fetchurl {
    url = "https://github.com/degenview/degenview/releases/download/v${finalAttrs.version}/DegenView-v${finalAttrs.version}-linux-x64.tar.gz";
    hash = "sha256-cBjtiKDuCDm76S57VrKVgMOYgXnCY7z0MlK0ik2IqjU=";
  };

  sourceRoot = ".";

  nativeBuildInputs = [
    autoPatchelfHook
    makeWrapper
  ];

  buildInputs = runtimeLibs;

  dontBuild = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 degenview $out/bin/degenview
    install -Dm644 degenview.png $out/share/icons/hicolor/256x256/apps/degenview.png
    install -Dm644 degenview.desktop $out/share/applications/degenview.desktop
    install -d $out/share/licenses/degenview
    install -m644 licenses/* $out/share/licenses/degenview/
    runHook postInstall
  '';

  postFixup = ''
    wrapProgram $out/bin/degenview \
      --prefix LD_LIBRARY_PATH : ${lib.makeLibraryPath runtimeLibs}
  '';

  meta = with lib; {
    description = "Open-source TradingView alternative with Pine Script and Binance data";
    homepage = "https://github.com/degenview/degenview";
    license = licenses.gpl3Only;
    mainProgram = "degenview";
    sourceProvenance = with sourceTypes; [ binaryNativeCode ];
    platforms = [ "x86_64-linux" ];
  };
})
