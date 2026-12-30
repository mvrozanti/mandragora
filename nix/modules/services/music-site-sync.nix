{ pkgs, ... }:

let
  oom = import ../../snippets/oom-classes.nix;
  sync = pkgs.writeShellApplication {
    name = "music-site-sync";
    runtimeInputs = with pkgs; [
      coreutils
      curl
      ffmpeg
      gnugrep
      mpc
      openssh
      rsync
    ];
    text = builtins.readFile ../../../.local/bin/music-site-sync.sh;
  };
  publish = pkgs.writeShellApplication {
    name = "music-publish";
    runtimeInputs = with pkgs; [
      coreutils
      gnugrep
      openssh
      rsync
    ];
    text = builtins.readFile ../../hosts/mandragora-vps/compose/music/publish.sh;
  };
in
{
  systemd.user.services.music-site-sync = {
    description = "Publish to music.mvr.ac whatever mpd has and the site does not";
    after = [ "mpd.service" ];
    environment = {
      MUSIC_PUBLISH = "${publish}/bin/music-publish";
      NIX_PATH = "nixpkgs=flake:nixpkgs";
    };
    path = [ "/run/current-system/sw" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${sync}/bin/music-site-sync";
      TimeoutStartSec = "2h";
      Slice = "heavy.slice";
      Nice = 15;
      CPUWeight = 20;
      IOSchedulingClass = "idle";
      MemoryMax = "14G";
      OOMScoreAdjust = oom.expendable;
    };
  };

  systemd.user.paths.music-site-sync = {
    description = "Bring music.mvr.ac up to date when MPD rewrites its database";
    wantedBy = [ "default.target" ];
    pathConfig.PathChanged = "%h/.local/share/mpd/tag_cache";
  };

  systemd.user.timers.music-site-sync = {
    description = "Catch what the database trigger missed, and retry what had to wait for the graphics card";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnStartupSec = "5min";
      OnUnitInactiveSec = "30min";
    };
  };
}
