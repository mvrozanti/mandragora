_: {
  services.scx-loader = {
    enable = true;
    config.default_sched = "scx_bpfland";
  };

  systemd.tmpfiles.rules = [ "w /sys/block/nvme*n*/queue/scheduler - - - - kyber" ];

  systemd.services."user@".serviceConfig.Delegate = "cpu io memory pids";
}
