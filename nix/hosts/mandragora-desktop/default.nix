{ config, ... }:

let
  models = builtins.fromJSON (builtins.readFile ../../snippets/local-llm-models.json);
in
{
  imports = [
    ../../pkgs/overlays.nix
    ../../modules/core/globals.nix
    ../../modules/core/vm.nix
    ../../modules/core/persistence-vms.nix
    ../../modules/core/storage.nix
    ../../modules/core/gdrive.nix
    ../../modules/core/impermanence.nix
    ../../modules/core/boot.nix
    ../../modules/core/graphics.nix
    ../../modules/core/secrets.nix
    ../../modules/core/binance.nix
    ../../modules/core/money-secrets.nix
    ../../modules/core/sops-decrypt.nix
    ../../modules/core/gen-prune.nix
    ../../modules/core/user-password-guard.nix
    ../../modules/core/security.nix
    ../../modules/core/service-lockdown.nix
    ../../modules/core/ssh-login-notify.nix
    ../../modules/core/wifi.nix
    ../../modules/core/net-failover.nix
    ../../modules/core/nic-eee.nix
    ../../modules/core/scheduling.nix
    ../../modules/core/ai-local.nix
    ../../modules/core/monitoring.nix
    ../../modules/core/backup.nix
    ../../modules/core/unit-health.nix
    ../../modules/core/vuln-scan.nix
    ../../modules/core/oom-forensics.nix
    ../../modules/core/oom-protection.nix
    ../../modules/core/zram-writeback.nix
    ../../modules/core/nix-auto-update.nix
    ../../modules/core/tailscale.nix
    ../../modules/core/docker.nix
    ../../modules/core/podman.nix
    ../../modules/desktop/hyprland.nix
    ../../modules/desktop/input-method.nix
    ../../modules/desktop/sddm.nix
    ../../modules/desktop/bluetooth.nix
    ../../modules/desktop/keyd.nix
    ../../modules/desktop/keyledsd.nix
    ../../modules/desktop/keystats.nix
    ../../modules/core/chrome-shim.nix
    ../../modules/core/rebuild-guard.nix
    ../../modules/desktop/ydotool.nix
    ../../modules/desktop/espanso.nix
    ../../modules/desktop/openrgb.nix
    ../../modules/desktop/kindle-sync.nix
    ../../modules/desktop/rival-mouse.nix
    ../../modules/desktop/seafile.nix
    ../../modules/desktop/phone-archiver.nix
    ../../modules/desktop/steam.nix
    ../../modules/desktop/gamepad.nix
    ../../modules/desktop/padmode.nix
    ../../modules/desktop/wine-gaming.nix
    ../../modules/desktop/eppctl.nix
    ../../modules/desktop/bf4.nix
    ../../modules/desktop/soundboard.nix
    ../../modules/desktop/mt5.nix
    ../../modules/desktop/minecraft.nix
    ../../modules/desktop/cc-lens.nix
    ../../modules/desktop/yt-cast.nix
    ../../modules/desktop/claude-code-update.nix
    ../../modules/desktop/pi.nix
    ../../modules/services/hub-services.nix
    ../../modules/services/bitcoind.nix
    ../../modules/services/btc-wealth-flow.nix
    ../../modules/services/ca-hunt.nix
    ../../modules/services/claude-web.nix
    ../../modules/services/cc-pocket.nix
    ../../modules/services/phone-bridge.nix
    ../../modules/services/plugin-slot.nix
    ../../modules/services/phone-ask.nix
    ../../modules/services/opencode.nix
    ../../modules/services/claude-bridge.nix
    ../../modules/services/slither-io.nix
    ../../modules/services/transmission-rpc-bridge.nix
    ../../modules/services/fly-brain.nix
    ../../modules/services/vj.nix
    ../../modules/services/smartdca.nix
    ../../modules/services/gpu-idle.nix
    ../../modules/services/lenia-bridge.nix
    ../../modules/services/mympd.nix
    ../../modules/services/mpd-vis.nix
    ../../modules/services/music-index-backup.nix
    ../../modules/services/music-site-sync.nix
    ../../modules/services/chess-engine.nix
    ../../modules/services/ticker.nix
    ../../modules/services/weather.nix
    ../../modules/services/kindle-agenda.nix
    ../../modules/services/filebrowser.nix
    ../../modules/services/rgb-control.nix
    ../../modules/services/ollama-context-proxy.nix
    ../../modules/services/gpu-status.nix
    ../../modules/services/status-snapshot.nix
    ../../modules/services/kindle-cam.nix
    ../../modules/services/kindle-sync-trigger.nix
    ../../modules/services/gource-renderer.nix
    ../../modules/services/gource-renderer-prewarm.nix
    ../../modules/services/ytdl-web.nix
    ../../modules/services/meme-web.nix
    ../../modules/services/emotion-web.nix
    ../../modules/services/voice-alter-core.nix
    ../../modules/services/voice-rvc.nix
    ../../modules/services/voice-convert-core.nix
    ../../modules/services/ocr-core.nix
    ../../modules/services/watermark-web.nix
    ../../modules/services/llm-visualizer.nix
    ../../modules/user/home-manager.nix
    ../../modules/audits/default.nix
  ];

  mandragora.profile = "desktop";
  mandragora.gdrive.enable = true;
  mandragora.ai.agentic.enable = true;
  mandragora.ai.aux.enable = true;
  mandragora.ai.extraModels = [
    models.gemma
    models.secondary
    models.embeddings
    models.coder
  ];
  services.mandragora-seafile.enable = true;
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 6682 ];

  nixpkgs.hostPlatform = "x86_64-linux";
  nixpkgs.config.allowUnfree = true;

  time.timeZone = "America/Sao_Paulo";
  i18n.defaultLocale = "en_US.UTF-8";

  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];
  nix.settings.auto-optimise-store = true;
  services.dbus.implementation = "broker";
  services.irqbalance.enable = true;
  # NVMe queue IRQs are kernel-managed; irqbalance can't move them and retries forever.
  systemd.services.irqbalance.serviceConfig.ExecStart = [
    ""
    "${config.services.irqbalance.package}/bin/irqbalance --journal --banmod=nvme"
  ];
  powerManagement.cpuFreqGovernor = "powersave";
  systemd.tmpfiles.rules = [
    "w /sys/devices/system/cpu/cpu*/cpufreq/energy_performance_preference - - - - performance"
  ];
  nix.gc = {
    automatic = true;
    dates = "weekly";
    options = "--delete-older-than 7d";
  };
  nix.settings.min-free = 50 * 1024 * 1024 * 1024;
  nix.settings.max-free = 100 * 1024 * 1024 * 1024;
  boot.loader.systemd-boot.configurationLimit = 10;

  system.stateVersion = "24.05";
  mandragora.keystats.captureText = {
    enable = true;
    allowedClasses = [ ];
    secretBlacklist = "keystats/words_basicauth";
  };
  mandragora.memeWeb = {
    enable = true;
    listenHost = "100.115.80.79";
    roots = [
      "/home/m/Documents/PhoneDownloads"
      "/mnt/toshiba/hdd/gdrive/Levv/4chan"
    ];
    sidecarRoots = [ "/home/m/Documents/PhoneDownloads" ];
  };
  mandragora.emotionWeb.enable = true;
  mandragora.voiceAlterCore.enable = true;
  mandragora.voiceRvc.enable = false;
  mandragora.voiceConvertCore.enable = true;
  mandragora.ocrCore.enable = true;
  mandragora.watermarkWeb.enable = true;
}
