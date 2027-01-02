{ inputs, ... }:
{
  nixpkgs.overlays = [
    # Only the waybar 0.15 recipe comes from the frozen set. Taking its built
    # package dragged an October openssl, glibc and gtk stack into the closure.
    (_: prev: {
      waybar = prev.callPackage "${inputs.nixpkgs-frozen}/pkgs/by-name/wa/waybar/package.nix" { };
    })
    (final: prev: {
      autoclaude = prev.callPackage ./autoclaude/default.nix { };
      axon = prev.callPackage ./axon/default.nix { };
      cc-lens = prev.callPackage ./cc-lens/default.nix { };
      fh6-tuner = prev.callPackage ./fh6-tuner/default.nix { };
      cc-pocket-bridge = prev.callPackage ./cc-pocket-bridge/default.nix { };
      claude-code = prev.callPackage ./claude-code/default.nix { };
      # Patches come from the fork in ~/Projects/crush (github.com/mvrozanti/crush,
      # branch mandragora): ctrl+s stashes the prompt, "/" is plain text, a
      # toggable context bar plus /context show what fills the window, and
      # `crush serve-phone` serves sessions to the mandragora phone app.
      # nixpkgs is behind on Crush, so 1.2.1 is pinned until it catches up.
      crush = prev.crush.overrideAttrs (
        old:
        {
          patches = (old.patches or [ ]) ++ [
            ./crush/patches/0001-feat-ui-stash-the-prompt-with-ctrl-s.patch
            ./crush/patches/0002-feat-ui-let-a-prompt-start-with-a-slash.patch
            ./crush/patches/0003-feat-ui-context-bar-and-context-composition.patch
            ./crush/patches/0004-feat-ui-contextbar-toggles-the-context-bar-from-inside.patch
            ./crush/patches/0005-feat-ui-complete-slash-commands-including-skills.patch
            ./crush/patches/0006-fix-ui-show-all-skills-in-slash-completion.patch
            ./crush/patches/0007-feat-phone-read-only-serve-phone-server-for-the-mand.patch
            ./crush/patches/0008-feat-phone-run-and-cancel-turns-from-the-phone-app.patch
            ./crush/patches/0009-feat-phone-stream-events-and-forward-permissions.patch
            ./crush/patches/0010-feat-phone-create-close-status-settings-and-file-bro.patch
            ./crush/patches/0011-feat-phone-generate-a-password-file-like-claude-brid.patch
            ./crush/patches/0012-feat-phone-serve-project-and-provider.patch
            ./crush/patches/0013-feat-phone-log-requests.patch
            ./crush/patches/0014-fix-phone-mark-sessions-live.patch
            ./crush/patches/0015-fix-phone-mark-only-current-live.patch
            ./crush/patches/0016-test-phone-pin-live-contract.patch
          ];
          # Run the phone contract tests at build time so a regression in the
          # /session shape trips the switch instead of the phone.
          doCheck = true;
          checkPhase = ''
            runHook preCheck
            go test ./internal/phone/...
            runHook postCheck
          '';
        }
        // prev.lib.optionalAttrs (prev.lib.versionOlder old.version "1.2.1") rec {
          version = "1.2.1";
          src = prev.fetchFromGitHub {
            owner = "charmbracelet";
            repo = "crush";
            tag = "v${version}";
            hash = "sha256-ZJlETzt2vtiFf2j71K1qEpmDFp7YsDrykxA8D9os7m0=";
          };
          vendorHash = "sha256-GxAC/bST//dly9bZw2KJm0fij6PClZrk2IP/hhM5z/E=";
          # go.mod names 1.27.5, but no dependency needs more than 1.27.0.
          postPatch = ''
            sed -i 's/^go 1\.27\.5$/go 1.27.0/' go.mod
          '';
        }
      );
      cursor = prev.callPackage ./cursor/default.nix { };
      # Pinned on 2026-10-24 for a security advisory fixed in 4.8.3; nixpkgs
      # ships 4.8.4 from December 2026 on, where the pinned build fails.
      electrum =
        if prev.lib.versionOlder prev.electrum.version "4.8.3" then
          prev.electrum.overrideAttrs (old: rec {
            version = "4.8.3";
            src = prev.fetchurl {
              url = "https://download.electrum.org/${version}/Electrum-${version}.tar.gz";
              hash = "sha256-30H6guV59yCjhZv/neCd2Yu5MHmwH6KXO3P9vb/ecog=";
            };
            postPatch = "";
            pythonRelaxDeps = old.pythonRelaxDeps ++ [ "certifi" ];
          })
        else
          prev.electrum;
      hypr-live-instance = final.writeShellApplication {
        name = "hypr-live-instance";
        runtimeInputs = [
          final.coreutils
          final.hyprland
        ];
        text = builtins.readFile ../../.local/bin/hypr-live-instance.sh;
      };
      # The zero-monitor Xwayland crash fix (PR #15890) shipped in 0.57.2, where the
      # patch no longer applies. Leaving newer versions untouched keeps them cached.
      hyprland =
        if prev.lib.versionOlder prev.hyprland.version "0.57.2" then
          prev.hyprland.overrideAttrs (old: {
            patches = (old.patches or [ ]) ++ [
              (prev.fetchurl {
                url = "https://github.com/hyprwm/Hyprland/commit/d8504461f0e9f95a5df9a0cdc0723d0ca6332888.patch";
                hash = "sha256-cZ8LzzU7fUzV7C2VOqFUOs4IOuqDHFtBQmGGgbTRjhw=";
              })
            ];
          })
        else
          prev.hyprland;
      materia-theme-transparent = prev.callPackage ./materia-theme-transparent/default.nix { };
      rtk = prev.callPackage ./rtk/default.nix { };
      tridactyl = prev.callPackage ./tridactyl/default.nix { };
      # Waybar 0.16 sends Lua dispatches on its own; the second patch is only
      # needed while waybar stays frozen at 0.15.
      waybar = prev.waybar.overrideAttrs (old: {
        patches = (old.patches or [ ]) ++ [
          ./waybar/drawer-toggle.patch
          ./waybar/hyprland-lua-dispatch.patch
        ];
      });
      degenview = prev.callPackage ./degenview/default.nix { };
      du-exporter = prev.callPackage ./du-exporter/default.nix { };
      mutt-oauth2 = prev.callPackage ./mutt-oauth2/default.nix { };
      mail-menu = final.callPackage ./mail-menu/default.nix { };
      ebpf-network-config = prev.callPackage ./ebpf-network-config/default.nix { };
      sddm-mandragora = prev.callPackage ./sddm-mandragora/default.nix { };
      yt-cast-mpv = final.callPackage ./yt-cast-mpv/default.nix { };
      nerd-fonts = prev.nerd-fonts // {
        iosevka = prev.callPackage ./iosevka-nerd-font-patched/default.nix {
          iosevkaNerd = prev.nerd-fonts.iosevka;
        };
      };
    })
  ];
}
