{ pkgs, ... }:

{
  # The phone's microphone as a desktop microphone. The app starts and stops it
  # through the phone bridge, and it ends by itself when nothing uses it. Not
  # part of the PipeWire config: changing that restarts the desktop's audio.
  systemd.user.services.phone-mic = {
    description = "The phone's microphone, over the tailnet, as a PipeWire source";
    after = [ "pipewire.service" ];
    path = [ pkgs.pipewire ];
    environment.PHONE_MIC_CONF = "${../../hosts/mandragora-phone/mic/mic.conf}";
    serviceConfig = {
      Type = "notify";
      ExecStart = "${pkgs.python3}/bin/python3 ${../../hosts/mandragora-phone/mic/mic.py}";
      Restart = "on-failure";
      RestartSec = "2s";
      TimeoutStartSec = "15s";
      TimeoutStopSec = "10s";
      MemoryMax = "256M";
      CPUWeight = 1000;
    };
  };
}
