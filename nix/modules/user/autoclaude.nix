{ pkgs, ... }:

{
  home.packages = [ pkgs.autoclaude ];

  systemd.user.services.autoclaude = {
    Unit = {
      Description = "Auto-dismiss Claude Code rate-limit picker + resume on reset";
      After = [ "graphical-session.target" ];
      PartOf = [ "graphical-session.target" ];
    };
    Service = {
      Type = "simple";
      ExecStartPre = "${
        pkgs.writeShellApplication {
          name = "wait-for-tmux";
          runtimeInputs = [
            pkgs.tmux
            pkgs.coreutils
          ];
          text = builtins.readFile ../../../.local/bin/wait-for-tmux.sh;
        }
      }/bin/wait-for-tmux";
      TimeoutStartSec = "infinity";
      ExecStart = "${pkgs.autoclaude}/bin/autoclaude -headless";
      Environment = [ "TMUX_TMPDIR=/run/user/1000" ];
      Restart = "on-failure";
      RestartSec = 5;
      StandardOutput = "journal";
      StandardError = "journal";
    };
    Install = {
      WantedBy = [ "default.target" ];
    };
  };
}
