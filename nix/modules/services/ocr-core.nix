{
  config,
  lib,
  pkgs,
  ...
}:

let
  oom = import ../../snippets/oom-classes.nix;
  cfg = config.mandragora.ocrCore;
  ocrPkg = pkgs.callPackage ../../pkgs/ocr-service.nix { };
  supervisor = import ../../pkgs/idle-socket-supervisor.nix { inherit pkgs; };
  unit = config.systemd.user.services.ocr-core;
  unitJson = pkgs.writeText "ocr-core-unit.json" (
    builtins.toJSON {
      name = "ocr-core";
      command = lib.splitString " " unit.serviceConfig.ExecStart;
      environment = lib.mapAttrs (_: toString) (lib.filterAttrs (_: v: v != null) unit.environment);
    }
  );
in
{
  options.mandragora.ocrCore = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Enable the ocr.mvr.ac screenshot→text service (port 8090, user service, socket-activated).";
    };
    listenHost = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Loopback address ocr-service binds behind the 8090 socket.";
    };
    model = lib.mkOption {
      type = lib.types.str;
      default = "qwen2.5vl:7b";
      description = "Ollama vision model used to read screenshots.";
    };
  };

  config = lib.mkIf cfg.enable {
    system.checks = [
      (pkgs.runCommand "ocr-starts-when-its-port-is-taken" {
        nativeBuildInputs = [ pkgs.python3 ];
      } "python3 ${../../snippets/test_idle_socket_supervisor.py} unit ${unitJson} && touch $out")
    ];

    systemd.user.sockets.ocr-core = {
      description = "ocr.mvr.ac socket — on-demand :8090";
      wantedBy = [ "sockets.target" ];
      listenStreams = [ "0.0.0.0:8090" ];
    };

    mandragora.hub.services.ocr-core = {
      maxRuntime = "12h";
      port = 8090;
      userService = true;
      systemd = {
        description = "ocr.mvr.ac — screenshot → text via Ollama vision";
        after = [ "ocr-core.socket" ];
        requires = [ "ocr-core.socket" ];
        environment = {
          OCR_LISTEN_HOST = cfg.listenHost;
          OCR_LISTEN_PORT = "@UPSTREAM_PORT@";
          OCR_MODEL = cfg.model;
          OLLAMA_BASE_URL = "http://127.0.0.1:11434";
          UPSTREAM_ADDR = "127.0.0.1";
          UPSTREAM_PORT = "auto";
          IDLE_TIMEOUT = "600";
          STARTUP_TIMEOUT = "300";
        };
        serviceConfig = {
          ExecStart = "${supervisor}/bin/idle-socket-supervisor ${ocrPkg}/bin/ocr-service";
          Restart = "on-failure";
          RestartSec = "5s";
          ProtectHome = false;
          PrivateTmp = true;
          NoNewPrivileges = true;
          RestrictAddressFamilies = "AF_UNIX AF_INET AF_INET6";
          MemoryMax = "1G";
          OOMScoreAdjust = oom.ordinary;
        };
      };
    };
  };
}
