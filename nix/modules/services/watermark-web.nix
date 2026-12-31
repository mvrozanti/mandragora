{
  config,
  lib,
  ...
}:

let
  oom = import ../../snippets/oom-classes.nix;
  cfg = config.mandragora.watermarkWeb;
  # The backend lives in a private project that owns its code and weights; it
  # installs this launcher, and the repo only declares how it is run and routed.
  launcher = "%h/.local/libexec/watermark-web";
in
{
  options.mandragora.watermarkWeb = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Enable watermark.mvr.ac, the watermark finder and remover (port 6693, user service, socket-activated).";
    };
    idleTimeout = lib.mkOption {
      type = lib.types.int;
      default = 600;
      description = "Seconds without a connection before the server exits. Models and the gpu-lock lease go after 300 s idle regardless.";
    };
  };

  config = lib.mkIf cfg.enable {
    systemd.user.sockets.watermark-web = {
      description = "watermark.mvr.ac socket — on-demand :6693";
      wantedBy = [ "sockets.target" ];
      listenStreams = [ "0.0.0.0:6693" ];
    };

    mandragora.hub.services.watermark-web = {
      port = 6693;
      userService = true;
      # 7.5 GB peak RSS measured while Qwen3-VL-4B loads. Swap off so a leak
      # fails fast here instead of pushing the session toward oomd.
      memoryMax = "12G";
      systemd = {
        description = "watermark.mvr.ac — find and remove watermarks";
        after = [ "watermark-web.socket" ];
        requires = [ "watermark-web.socket" ];
        unitConfig.ConditionPathExists = [
          "/dev/nvidia0"
          launcher
        ];
        path = [ "/run/current-system/sw" ];
        environment = {
          UNMARK_HOST = "127.0.0.1";
          UNMARK_PORT = "@UPSTREAM_PORT@";
          UPSTREAM_ADDR = "127.0.0.1";
          UPSTREAM_PORT = "auto";
          IDLE_TIMEOUT = toString cfg.idleTimeout;
          STARTUP_TIMEOUT = "120";
        };
        serviceConfig = {
          ExecStart = "/run/current-system/sw/bin/idle-socket-supervisor ${launcher}";
          MemorySwapMax = 0;
          OOMScoreAdjust = oom.first;
          Restart = "on-failure";
          RestartSec = "10s";
          TimeoutStartSec = "3min";
        };
      };
    };
  };
}
