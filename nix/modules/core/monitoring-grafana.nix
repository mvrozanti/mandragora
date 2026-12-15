{
  config,
  pkgs,
  lib,
  ...
}:

let
  tailnet = builtins.fromJSON (builtins.readFile ../../snippets/tailnet.json);
  xd = import ./monitoring-exprs.nix {
    instance = "mandragora-desktop";
    disk = "nvme0n1";
    nic = "enp8s0";
  };
  publicPort = 3000;
  grafanaPort = 13000;
  waitForPort = pkgs.writeShellScript "wait-for-port" (
    builtins.readFile ../../../.local/bin/wait-for-port.sh
  );
  mkSystemDashboard =
    {
      title,
      uid,
      instance,
      nic,
      disk,
      refresh ? "30s",
      withGpu ? false,
      withCpuTemp ? false,
      withEbpf ? false,
      withDirsize ? false,
      withFsUsage ? false,
      withPressure ? false,
      withProcs ? false,
    }:
    let
      inst = ''instance="${instance}"'';
      x = import ./monitoring-exprs.nix { inherit instance disk nic; };
      ds = {
        type = "prometheus";
        uid = "prometheus";
      };
      mkT = i: expr: legend: {
        datasource = ds;
        inherit expr;
        legendFormat = legend;
        refId = builtins.substring i 1 "ABCDEF";
      };
      st = color: value: { inherit color value; };
      neutral = [ (st "text" null) ];
      psiIo = [
        (st "green" null)
        (st "#EAB839" 15)
        (st "orange" 30)
        (st "red" 50)
      ];
      psiMem = [
        (st "green" null)
        (st "#EAB839" 8)
        (st "orange" 20)
        (st "red" 40)
      ];
      psiCpu = [
        (st "green" null)
        (st "#EAB839" 5)
        (st "orange" 12)
        (st "red" 25)
      ];
      loadPc = [
        (st "green" null)
        (st "#EAB839" 80)
        (st "orange" 120)
        (st "red" 200)
      ];
      swapRate = [
        (st "green" null)
        (st "#EAB839" 200)
        (st "orange" 1500)
        (st "red" 6000)
      ];
      blocked = [
        (st "green" null)
        (st "#EAB839" 1)
        (st "orange" 4)
        (st "red" 12)
      ];
      diskUtil = [
        (st "green" null)
        (st "#EAB839" 50)
        (st "orange" 75)
        (st "red" 92)
      ];
      memUsed = [
        (st "green" null)
        (st "#EAB839" 70)
        (st "orange" 85)
        (st "red" 94)
      ];
      memFree = [
        (st "red" null)
        (st "orange" 2)
        (st "#EAB839" 5)
        (st "green" 10)
      ];
      pos = x: y: w: h: {
        inherit
          x
          y
          w
          h
          ;
      };
      mkRow = id: rowTitle: y: {
        inherit id;
        title = rowTitle;
        type = "row";
        collapsed = false;
        panels = [ ];
        gridPos = pos 0 y 24 1;
      };
      mkGauge =
        {
          id,
          title,
          expr,
          gridPos,
          unit ? "percent",
          max ? 100,
          steps ? neutral,
        }:
        {
          inherit id title gridPos;
          type = "gauge";
          datasource = ds;
          targets = [ (mkT 0 expr "") ];
          fieldConfig = {
            defaults = {
              inherit unit max;
              min = 0;
              color.mode = "thresholds";
              thresholds = {
                mode = "absolute";
                inherit steps;
              };
            };
            overrides = [ ];
          };
          options = {
            showThresholdLabels = false;
            showThresholdMarkers = true;
            reduceOptions = {
              calcs = [ "lastNotNull" ];
              fields = "";
              values = false;
            };
          };
        };
      mkStat =
        {
          id,
          title,
          expr,
          gridPos,
          unit ? "percent",
          decimals ? 1,
          steps ? neutral,
          graphMode ? "area",
        }:
        {
          inherit id title gridPos;
          type = "stat";
          datasource = ds;
          targets = [ (mkT 0 expr "") ];
          fieldConfig = {
            defaults = {
              inherit unit decimals;
              color.mode = "thresholds";
              thresholds = {
                mode = "absolute";
                inherit steps;
              };
            };
            overrides = [ ];
          };
          options = {
            inherit graphMode;
            colorMode = "value";
            justifyMode = "auto";
            textMode = "auto";
            reduceOptions = {
              calcs = [ "lastNotNull" ];
              fields = "";
              values = false;
            };
          };
        };
      mkTs =
        {
          id,
          title,
          targets,
          gridPos,
          unit ? "percent",
          steps ? neutral,
          fillOpacity ? 16,
          description ? null,
        }:
        {
          inherit
            id
            title
            gridPos
            targets
            ;
          type = "timeseries";
          datasource = ds;
          fieldConfig = {
            defaults = {
              inherit unit;
              color.mode = if steps == neutral then "palette-classic" else "thresholds";
              custom = {
                inherit fillOpacity;
                gradientMode = "opacity";
                lineWidth = 1;
                showPoints = "never";
                spanNulls = true;
              };
              thresholds = {
                mode = "absolute";
                inherit steps;
              };
            };
            overrides = [ ];
          };
          options = {
            legend = {
              displayMode = "list";
              placement = "bottom";
              showLegend = true;
            };
            tooltip = {
              mode = "multi";
              sort = "desc";
            };
          };
        }
        // lib.optionalAttrs (description != null) { inherit description; };
      mkBar =
        {
          id,
          title,
          expr,
          legend,
          gridPos,
          unit,
          steps ? neutral,
        }:
        {
          inherit id title gridPos;
          type = "bargauge";
          datasource = ds;
          targets = [ (mkT 0 expr legend) ];
          fieldConfig = {
            defaults = {
              inherit unit;
              min = 0;
              color.mode = "thresholds";
              thresholds = {
                mode = "absolute";
                inherit steps;
              };
            };
            overrides = [ ];
          };
          options = {
            displayMode = "gradient";
            orientation = "horizontal";
            showUnfilled = true;
            reduceOptions = {
              calcs = [ "lastNotNull" ];
              fields = "";
              values = false;
            };
          };
        };

      eCpuBusy = x.cpuBusy;
      eIowait = x.iowait;
      eLoadPc = x.loadPc;
      eDiskUtil = x.diskUtil;
      eMemUsed = x.memUsed;
      eMemAvail = x.memAvail;
      eSwapUsed = x.swapUsed;
      eSwapOut = x.swapOut;
      eSwapIn = x.swapIn;
      eMajflt = x.majflt;
      ePsiIo = x.psiIo;
      ePsiMem = x.psiMem;
      ePsiCpu = x.psiCpu;

      gaugesPressure = [
        (mkGauge {
          id = 10;
          title = "I/O pressure";
          expr = ePsiIo;
          gridPos = pos 0 1 4 6;
          steps = psiIo;
        })
        (mkGauge {
          id = 11;
          title = "Memory pressure";
          expr = ePsiMem;
          gridPos = pos 4 1 4 6;
          steps = psiMem;
        })
        (mkGauge {
          id = 12;
          title = "CPU pressure";
          expr = ePsiCpu;
          gridPos = pos 8 1 4 6;
          steps = psiCpu;
        })
        (mkGauge {
          id = 13;
          title = "Load per core";
          expr = eLoadPc;
          gridPos = pos 12 1 4 6;
          max = 200;
          steps = loadPc;
        })
        (mkGauge {
          id = 14;
          title = "${disk} busy";
          expr = eDiskUtil;
          gridPos = pos 16 1 4 6;
          steps = diskUtil;
        })
        (mkGauge {
          id = 15;
          title = "Memory used";
          expr = eMemUsed;
          gridPos = pos 20 1 4 6;
          steps = memUsed;
        })
      ];
      gaugesPlain = [
        (mkGauge {
          id = 10;
          title = "Load per core";
          expr = eLoadPc;
          gridPos = pos 0 1 8 6;
          max = 200;
          steps = loadPc;
        })
        (mkGauge {
          id = 11;
          title = "${disk} busy";
          expr = eDiskUtil;
          gridPos = pos 8 1 8 6;
          steps = diskUtil;
        })
        (mkGauge {
          id = 12;
          title = "Memory used";
          expr = eMemUsed;
          gridPos = pos 16 1 8 6;
          steps = memUsed;
        })
      ];
      chartLeft =
        if withPressure then
          mkTs {
            id = 20;
            title = "Pressure — % of wall time tasks lose";
            targets = [
              (mkT 0 ePsiIo "I/O")
              (mkT 1 ePsiMem "memory")
              (mkT 2 ePsiCpu "CPU")
            ];
            gridPos = pos 0 7 12 7;
            steps = psiIo;
            description = "node_pressure_* from /proc/pressure. The single best answer to which resource is stalling.";
          }
        else
          mkTs {
            id = 20;
            title = "CPU busy and iowait";
            targets = [
              (mkT 0 eCpuBusy "busy")
              (mkT 1 eIowait "iowait")
            ];
            gridPos = pos 0 7 12 7;
            description = "This kernel exposes no /proc/pressure, so busy and iowait stand in for it.";
          };
      chartRight = mkTs {
        id = 21;
        title = "Saturation — swap out/s, major faults/s, ${disk} busy %";
        targets = [
          (mkT 0 eSwapOut "swap out/s")
          (mkT 1 eMajflt "major faults/s")
          (mkT 2 eDiskUtil "${disk} busy %")
        ];
        gridPos = pos 12 7 12 7;
        unit = "short";
        steps = swapRate;
      };
      statStrip = [
        (mkStat {
          id = 30;
          title = "Blocked (D)";
          expr = x.procsBlocked;
          gridPos = pos 0 14 4 5;
          unit = "short";
          decimals = 0;
          steps = blocked;
        })
        (mkStat {
          id = 31;
          title = "Runnable";
          expr = x.procsRunning;
          gridPos = pos 4 14 4 5;
          unit = "short";
          decimals = 0;
        })
        (mkStat {
          id = 32;
          title = "Memory available";
          expr = eMemAvail;
          gridPos = pos 8 14 4 5;
          unit = "decgbytes";
          steps = memFree;
        })
        (mkStat {
          id = 33;
          title = "Swap used";
          expr = eSwapUsed;
          gridPos = pos 12 14 4 5;
          unit = "decgbytes";
        })
        (mkStat {
          id = 34;
          title = "Load 1m";
          expr = x.load1;
          gridPos = pos 16 14 4 5;
          unit = "short";
        })
        (mkStat {
          id = 35;
          title = "Uptime";
          expr = x.uptime;
          gridPos = pos 20 14 4 5;
          unit = "s";
          decimals = 0;
          graphMode = "none";
        })
      ];

      yWho = 19;
      whoH = if withProcs then 16 else 0;
      whoPanels = lib.optionals withProcs [
        (mkRow 40 "Who — by program name" yWho)
        (mkTs {
          id = 41;
          title = "CPU by program — % of one core";
          targets = [ (mkT 0 x.namedCpu "{{groupname}}") ];
          gridPos = pos 0 (yWho + 1) 12 8;
          description = "Named by process-exporter matchers: firefox, kitty, claude, claude-deepseek, hyprland, ea-desktop. One series per program, not per PID and not per cgroup path.";
        })
        (mkTs {
          id = 42;
          title = "Memory by program";
          targets = [
            (mkT 0 x.namedMem "{{groupname}}")
          ];
          gridPos = pos 12 (yWho + 1) 12 8;
          unit = "bytes";
        })
        (mkBar {
          id = 43;
          title = "Swapped out by program";
          expr = x.namedSwap;
          legend = "{{groupname}}";
          gridPos = pos 0 (yWho + 9) 8 7;
          unit = "bytes";
        })
        (mkBar {
          id = 44;
          title = "Major faults/s by program";
          expr = x.namedMajflt;
          legend = "{{groupname}}";
          gridPos = pos 8 (yWho + 9) 8 7;
          unit = "short";
          steps = swapRate;
        })
        (mkBar {
          id = 45;
          title = "Disk write/s by program";
          expr = x.namedWrite;
          legend = "{{groupname}}";
          gridPos = pos 16 (yWho + 9) 8 7;
          unit = "Bps";
        })
      ];

      ySys = yWho + whoH;
      sysPanels = [
        (mkRow 50 "History" ySys)
        (mkTs {
          id = 51;
          title = "CPU and memory";
          targets = [
            (mkT 0 eCpuBusy "CPU %")
            (mkT 1 eMemUsed "memory %")
          ];
          gridPos = pos 0 (ySys + 1) 12 8;
        })
        (mkTs {
          id = 52;
          title = "CPU by mode";
          targets = [
            (mkT 0 x.cpuByMode "{{mode}}")
          ];
          gridPos = pos 12 (ySys + 1) 12 8;
        })
        (mkTs {
          id = 53;
          title = "Disk I/O (${disk})";
          targets = [
            (mkT 0 x.diskRead "read")
            (mkT 1 x.diskWrite "write")
          ];
          gridPos = pos 0 (ySys + 9) 12 8;
          unit = "Bps";
        })
        (mkTs {
          id = 54;
          title = "Network traffic (${nic})";
          targets = [
            (mkT 0 x.rx "rx")
            (mkT 1 x.tx "tx")
          ];
          gridPos = pos 12 (ySys + 9) 12 8;
          unit = "Bps";
        })
        (mkTs {
          id = 55;
          title = "Swap traffic";
          targets = [
            (mkT 0 eSwapOut "out")
            (mkT 1 eSwapIn "in")
          ];
          gridPos = pos 0 (ySys + 17) 12 7;
          unit = "short";
          steps = swapRate;
        })
        (mkStat {
          id = 56;
          title = "RX, last 24 h";
          expr = x.rxToday;
          gridPos = pos 12 (ySys + 17) 6 7;
          unit = "bytes";
        })
        (mkStat {
          id = 57;
          title = "TX, last 24 h";
          expr = x.txToday;
          gridPos = pos 18 (ySys + 17) 6 7;
          unit = "bytes";
        })
      ];

      yEbpf = ySys + 24;
      ebpfH = if withEbpf then 10 else 0;
      ebpfPanels = lib.optionals withEbpf [
        (mkRow 60 "WAN traffic by cgroup (eBPF)" yEbpf)
        (mkTs {
          id = 61;
          title = "Top 10 cgroups — WAN TCP RX";
          targets = [
            (mkT 0 x.ebpfRx "{{cgroup}}")
          ];
          gridPos = pos 0 (yEbpf + 1) 12 9;
          unit = "Bps";
        })
        (mkTs {
          id = 62;
          title = "Top 10 cgroups — WAN TCP TX";
          targets = [
            (mkT 0 x.ebpfTx "{{cgroup}}")
          ];
          gridPos = pos 12 (yEbpf + 1) 12 9;
          unit = "Bps";
        })
      ];

      yCpuTemp = yEbpf + ebpfH;
      cpuTempH = if withCpuTemp then 9 else 0;
      cpuTempPanels = lib.optionals withCpuTemp [
        (mkRow 65 "CPU" yCpuTemp)
        (mkTs {
          id = 66;
          title = "CPU temperature";
          targets = [ (mkT 0 x.cpuTemps "{{label}}") ];
          gridPos = pos 0 (yCpuTemp + 1) 18 8;
          unit = "celsius";
          fillOpacity = 0;
        })
        (mkStat {
          id = 67;
          title = "CPU temp (Tctl)";
          expr = x.cpuTemp;
          gridPos = pos 18 (yCpuTemp + 1) 6 8;
          unit = "celsius";
          decimals = 0;
          steps = [
            (st "green" null)
            (st "#EAB839" 75)
            (st "orange" 85)
            (st "red" 93)
          ];
        })
      ];

      yGpu = yCpuTemp + cpuTempH;
      gpuH = if withGpu then 9 else 0;
      gpuPanels = lib.optionals withGpu [
        (mkRow 70 "GPU" yGpu)
        (mkTs {
          id = 71;
          title = "GPU utilisation";
          targets = [
            (mkT 0 x.gpuUtil "gpu")
            (mkT 1 x.gpuMem "vram")
          ];
          gridPos = pos 0 (yGpu + 1) 18 8;
        })
        (mkStat {
          id = 72;
          title = "GPU temp";
          expr = x.gpuTemp;
          gridPos = pos 18 (yGpu + 1) 6 8;
          unit = "celsius";
          decimals = 0;
          steps = [
            (st "green" null)
            (st "#EAB839" 70)
            (st "orange" 80)
            (st "red" 87)
          ];
        })
      ];

      yFs = yGpu + gpuH;
      fsH = if withFsUsage then 9 else 0;
      fsPanels = lib.optionals withFsUsage [
        (mkRow 80 "Filesystem" yFs)
        (mkTs {
          id = 81;
          title = "Filesystem used %";
          targets = [
            (mkT 0
              "100 * (1 - (node_filesystem_avail_bytes{${inst},fstype!~\"tmpfs|overlay|squashfs\"} / node_filesystem_size_bytes{${inst},fstype!~\"tmpfs|overlay|squashfs\"}))"
              "{{mountpoint}}"
            )
          ];
          gridPos = pos 0 (yFs + 1) 18 8;
        })
        (mkStat {
          id = 82;
          title = "Root FS free";
          expr = x.rootFree;
          gridPos = pos 18 (yFs + 1) 6 8;
          unit = "bytes";
        })
      ];

      yDir = yFs + fsH;
      dirPanels = lib.optionals withDirsize [
        (mkRow 90 "Directory activity" yDir)
        (mkTs {
          id = 91;
          title = "Top 10 size changes (abs)";
          targets = [ (mkT 0 x.dirSize "{{path}}") ];
          gridPos = pos 0 (yDir + 1) 12 9;
          unit = "bytes";
        })
        (mkTs {
          id = 92;
          title = "Top 10 file count changes (abs)";
          targets = [ (mkT 0 x.dirCount "{{path}}") ];
          gridPos = pos 12 (yDir + 1) 12 9;
          unit = "short";
        })
      ];
    in
    {
      inherit title uid refresh;
      schemaVersion = 38;
      version = 1;
      graphTooltip = 1;
      time = {
        from = "now-24h";
        to = "now";
      };
      timepicker.refresh_intervals = [
        "10s"
        "30s"
        "1m"
        "5m"
        "15m"
      ];
      panels = [
        (mkRow 1 "Right now" 0)
      ]
      ++ (if withPressure then gaugesPressure else gaugesPlain)
      ++ [
        chartLeft
        chartRight
      ]
      ++ statStrip
      ++ whoPanels
      ++ sysPanels
      ++ ebpfPanels
      ++ cpuTempPanels
      ++ gpuPanels
      ++ fsPanels
      ++ dirPanels;
    };

  dashboardDesktop = mkSystemDashboard {
    title = "Mandragora Desktop";
    uid = "mandragora-desktop";
    instance = "mandragora-desktop";
    nic = "enp8s0";
    disk = "nvme0n1";
    refresh = "10s";
    withGpu = true;
    withCpuTemp = true;
    withEbpf = true;
    withDirsize = true;
    withPressure = true;
    withProcs = true;
  };

  dashboardVps = mkSystemDashboard {
    title = "Mandragora VPS";
    uid = "mandragora-vps";
    instance = "mandragora-vps";
    nic = "eth0";
    disk = "sda";
    refresh = "1m";
    withGpu = false;
    withEbpf = false;
    withDirsize = false;
    withFsUsage = true;
  };

  dashboardKindle =
    let
      inst = ''instance="mandragora-kindle"'';
      ds = {
        type = "prometheus";
        uid = "prometheus";
      };
      target = expr: legend: [
        {
          datasource = ds;
          inherit expr;
          legendFormat = legend;
          refId = "A";
        }
      ];
    in
    {
      title = "Mandragora Kindle";
      uid = "mandragora-kindle";
      schemaVersion = 38;
      version = 1;
      refresh = "5m";
      time = {
        from = "now-7d";
        to = "now";
      };
      panels = [
        {
          id = 1;
          type = "row";
          title = "Device";
          collapsed = false;
          gridPos = {
            x = 0;
            y = 0;
            w = 24;
            h = 1;
          };
        }
        {
          id = 2;
          type = "stat";
          title = "Reachable";
          gridPos = {
            x = 0;
            y = 1;
            w = 4;
            h = 4;
          };
          targets = target "kindle_up{${inst}}" "up";
          fieldConfig.defaults = {
            unit = "short";
            mappings = [
              {
                type = "value";
                options = {
                  "0" = {
                    text = "down";
                    color = "red";
                  };
                  "1" = {
                    text = "up";
                    color = "green";
                  };
                };
              }
            ];
          };
        }
        {
          id = 3;
          type = "stat";
          title = "Monitoring";
          gridPos = {
            x = 4;
            y = 1;
            w = 4;
            h = 4;
          };
          targets = target "kindle_monitor_enabled{${inst}}" "monitor";
          fieldConfig.defaults = {
            unit = "short";
            mappings = [
              {
                type = "value";
                options = {
                  "0" = {
                    text = "paused";
                    color = "text";
                  };
                  "1" = {
                    text = "on";
                    color = "green";
                  };
                };
              }
            ];
          };
        }
        {
          id = 4;
          type = "stat";
          title = "Battery";
          gridPos = {
            x = 8;
            y = 1;
            w = 4;
            h = 4;
          };
          targets = target "kindle_battery_percent{${inst}}" "battery";
          fieldConfig.defaults = {
            unit = "percent";
            min = 0;
            max = 100;
            thresholds = {
              mode = "absolute";
              steps = [
                {
                  color = "red";
                  value = null;
                }
                {
                  color = "orange";
                  value = 20;
                }
                {
                  color = "green";
                  value = 40;
                }
              ];
            };
          };
        }
        {
          id = 5;
          type = "stat";
          title = "Storage used";
          gridPos = {
            x = 12;
            y = 1;
            w = 4;
            h = 4;
          };
          targets = target "kindle_storage_used_percent{${inst}}" "used";
          fieldConfig.defaults = {
            unit = "percent";
            min = 0;
            max = 100;
          };
        }
        {
          id = 6;
          type = "stat";
          title = "Artworks";
          gridPos = {
            x = 16;
            y = 1;
            w = 4;
            h = 4;
          };
          targets = target "kindle_art_images{${inst}}" "art";
          fieldConfig.defaults.unit = "short";
        }
        {
          id = 7;
          type = "stat";
          title = "Uptime";
          gridPos = {
            x = 20;
            y = 1;
            w = 4;
            h = 4;
          };
          targets = target "kindle_uptime_seconds{${inst}}" "uptime";
          fieldConfig.defaults.unit = "s";
        }
        {
          id = 8;
          type = "row";
          title = "History";
          collapsed = false;
          gridPos = {
            x = 0;
            y = 5;
            w = 24;
            h = 1;
          };
        }
        {
          id = 9;
          type = "timeseries";
          title = "Battery";
          gridPos = {
            x = 0;
            y = 6;
            w = 12;
            h = 9;
          };
          targets = [
            {
              datasource = ds;
              expr = "kindle_battery_percent{${inst}}";
              legendFormat = "battery %";
              refId = "A";
            }
            {
              datasource = ds;
              expr = "kindle_charging{${inst}} * 100";
              legendFormat = "charging";
              refId = "B";
            }
          ];
          fieldConfig.defaults = {
            unit = "percent";
            min = 0;
            max = 100;
            custom = {
              fillOpacity = 15;
              gradientMode = "none";
            };
          };
          options = {
            legend = {
              displayMode = "list";
              placement = "bottom";
            };
            tooltip = {
              mode = "multi";
              sort = "desc";
            };
          };
        }
        {
          id = 10;
          type = "timeseries";
          title = "Services";
          gridPos = {
            x = 12;
            y = 6;
            w = 12;
            h = 9;
          };
          targets = target "kindle_service_up{${inst}}" "{{service}}";
          fieldConfig.defaults = {
            unit = "short";
            min = 0;
            max = 1;
            custom = {
              fillOpacity = 20;
              lineInterpolation = "stepAfter";
            };
          };
          options = {
            legend = {
              displayMode = "list";
              placement = "bottom";
            };
            tooltip = {
              mode = "multi";
              sort = "desc";
            };
          };
        }
        {
          id = 11;
          type = "timeseries";
          title = "Storage used";
          gridPos = {
            x = 0;
            y = 15;
            w = 12;
            h = 8;
          };
          targets = target "kindle_storage_used_percent{${inst}}" "used %";
          fieldConfig.defaults = {
            unit = "percent";
            min = 0;
            max = 100;
            custom = {
              fillOpacity = 15;
            };
          };
          options.legend = {
            displayMode = "list";
            placement = "bottom";
          };
        }
        {
          id = 12;
          type = "timeseries";
          title = "Poll duration";
          gridPos = {
            x = 12;
            y = 15;
            w = 12;
            h = 8;
          };
          targets = target "kindle_scrape_duration_seconds{${inst}}" "ssh round trip";
          fieldConfig.defaults = {
            unit = "s";
            custom = {
              fillOpacity = 10;
            };
          };
          options.legend = {
            displayMode = "list";
            placement = "bottom";
          };
        }
      ];
    };

  dashboardDir = pkgs.linkFarm "mandragora-grafana-dashboards" [
    {
      name = "mandragora-desktop.json";
      path = pkgs.writeText "mandragora-desktop.json" (builtins.toJSON dashboardDesktop);
    }
    {
      name = "mandragora-vps.json";
      path = pkgs.writeText "mandragora-vps.json" (builtins.toJSON dashboardVps);
    }
    {
      name = "mandragora-kindle.json";
      path = pkgs.writeText "mandragora-kindle.json" (builtins.toJSON dashboardKindle);
    }
  ];

  tgt = expr: legend: { inherit expr legend; };
  mkPanel = key: kind: title: unit: targets: {
    inherit
      key
      kind
      title
      unit
      targets
      ;
  };
  phonePanels = [
    (mkPanel "io-pressure" "stat" "I/O pressure" "percent" [ (tgt xd.psiIo "") ])
    (mkPanel "mem-pressure" "stat" "Memory pressure" "percent" [ (tgt xd.psiMem "") ])
    (mkPanel "cpu-pressure" "stat" "CPU pressure" "percent" [ (tgt xd.psiCpu "") ])
    (mkPanel "load-core" "stat" "Load per core" "percent" [ (tgt xd.loadPc "") ])
    (mkPanel "disk-busy" "stat" "nvme0n1 busy" "percent" [ (tgt xd.diskUtil "") ])
    (mkPanel "mem-used" "stat" "Memory used" "percent" [ (tgt xd.memUsed "") ])
    (mkPanel "pressure" "chart" "Pressure — % of wall time tasks lose" "percent" [
      (tgt xd.psiIo "I/O")
      (tgt xd.psiMem "memory")
      (tgt xd.psiCpu "CPU")
    ])
    (mkPanel "saturation" "chart" "Saturation — swap out/s, major faults/s, disk busy %" "short" [
      (tgt xd.swapOut "swap out/s")
      (tgt xd.majflt "major faults/s")
      (tgt xd.diskUtil "nvme0n1 busy %")
    ])
    (mkPanel "blocked" "stat" "Blocked (D)" "short" [ (tgt xd.procsBlocked "") ])
    (mkPanel "runnable" "stat" "Runnable" "short" [ (tgt xd.procsRunning "") ])
    (mkPanel "mem-avail" "stat" "Memory available" "decgbytes" [ (tgt xd.memAvail "") ])
    (mkPanel "swap-used" "stat" "Swap used" "decgbytes" [ (tgt xd.swapUsed "") ])
    (mkPanel "load1m" "stat" "Load 1m" "short" [ (tgt xd.load1 "") ])
    (mkPanel "uptime" "stat" "Uptime" "s" [ (tgt xd.uptime "") ])
    (mkPanel "cpu-prog" "chart" "CPU by program — % of one core" "percent" [
      (tgt xd.namedCpu "{{groupname}}")
    ])
    (mkPanel "mem-prog" "bar" "Memory by program" "bytes" [ (tgt xd.namedMem "{{groupname}}") ])
    (mkPanel "swap-prog" "bar" "Swapped out by program" "bytes" [ (tgt xd.namedSwap "{{groupname}}") ])
    (mkPanel "majflt-prog" "bar" "Major faults/s by program" "short" [
      (tgt xd.namedMajflt "{{groupname}}")
    ])
    (mkPanel "write-prog" "bar" "Disk write/s by program" "Bps" [ (tgt xd.namedWrite "{{groupname}}") ])
    (mkPanel "cpu" "chart" "CPU busy and iowait" "percent" [
      (tgt xd.cpuBusy "busy")
      (tgt xd.iowait "iowait")
    ])
    (mkPanel "cpu-mem" "chart" "CPU and memory" "percent" [
      (tgt xd.cpuBusy "CPU %")
      (tgt xd.memUsed "memory %")
    ])
    (mkPanel "cpu-mode" "chart" "CPU by mode" "percent" [ (tgt xd.cpuByMode "{{mode}}") ])
    (mkPanel "disk-io" "chart" "Disk I/O (nvme0n1)" "Bps" [
      (tgt xd.diskRead "read")
      (tgt xd.diskWrite "write")
    ])
    (mkPanel "net" "chart" "Network traffic (enp8s0)" "Bps" [
      (tgt xd.rx "rx")
      (tgt xd.tx "tx")
    ])
    (mkPanel "swap" "chart" "Swap traffic" "short" [
      (tgt xd.swapOut "out")
      (tgt xd.swapIn "in")
    ])
    (mkPanel "rx-today" "stat" "RX, last 24 h" "bytes" [ (tgt xd.rxToday "") ])
    (mkPanel "tx-today" "stat" "TX, last 24 h" "bytes" [ (tgt xd.txToday "") ])
    (mkPanel "ebpf-rx" "chart" "Top 10 cgroups — WAN TCP RX" "Bps" [ (tgt xd.ebpfRx "{{cgroup}}") ])
    (mkPanel "ebpf-tx" "chart" "Top 10 cgroups — WAN TCP TX" "Bps" [ (tgt xd.ebpfTx "{{cgroup}}") ])
    (mkPanel "cpu-temp" "chart" "CPU temperature" "celsius" [ (tgt xd.cpuTemps "{{label}}") ])
    (mkPanel "tctl" "stat" "CPU temp (Tctl)" "celsius" [ (tgt xd.cpuTemp "") ])
    (mkPanel "gpu" "chart" "GPU utilisation" "percent" [
      (tgt xd.gpuUtil "gpu")
      (tgt xd.gpuMem "vram")
    ])
    (mkPanel "gpu-temp" "stat" "GPU temp" "celsius" [ (tgt xd.gpuTemp "") ])
    (mkPanel "dir-size" "chart" "Top 10 size changes (abs)" "bytes" [ (tgt xd.dirSize "{{path}}") ])
    (mkPanel "dir-count" "chart" "Top 10 file count changes (abs)" "short" [
      (tgt xd.dirCount "{{path}}")
    ])
  ];
  phoneMetricsJson = pkgs.writeText "phone-metrics-panels.json" (
    builtins.toJSON {
      range = {
        default = "6h";
        options = [
          "1h"
          "6h"
          "24h"
          "7d"
        ];
      };
      panels = phonePanels;
    }
  );
in

{
  options.mandragora.monitoring.phonePanelsJson = lib.mkOption {
    type = lib.types.path;
    default = pkgs.writeText "phone-metrics-panels-empty.json" "{\"panels\":[]}";
    description = "phone metrics panels manifest served by phone-bridge /api/metrics";
  };

  config = {
    mandragora.monitoring.phonePanelsJson = phoneMetricsJson;

    systemd.services.grafana = {
      wantedBy = lib.mkForce [ ];
      unitConfig.StopWhenUnneeded = true;
      path = [ pkgs.coreutils ];
      serviceConfig = {
        MemoryMax = "1G";
        ExecStartPost = "${waitForPort} 127.0.0.1 ${toString grafanaPort} 60";
      };
    };

    systemd.sockets.grafana-proxy = {
      description = "grafana socket: holds :${toString publicPort} while grafana itself is stopped";
      wantedBy = [ "sockets.target" ];
      listenStreams = [ "0.0.0.0:${toString publicPort}" ];
    };

    systemd.services.grafana-proxy = {
      description = "grafana wake path: the first connection starts grafana, and 15 minutes without one stops it again";
      requires = [
        "grafana-proxy.socket"
        "grafana.service"
      ];
      after = [
        "grafana-proxy.socket"
        "grafana.service"
      ];
      serviceConfig.ExecStart = "${config.systemd.package}/lib/systemd/systemd-socket-proxyd --exit-idle-time=15min 127.0.0.1:${toString grafanaPort}";
    };

    services.grafana = {
      enable = true;
      settings = {
        server = {
          protocol = "http";
          http_addr = "127.0.0.1";
          http_port = grafanaPort;
        };
        analytics = {
          reporting_enabled = false;
          check_for_updates = false;
          check_for_plugin_updates = false;
        };
        security.secret_key = "$__file{${config.sops.secrets."grafana/secret_key".path}}";
        users.allow_sign_up = false;
        "auth" = {
          disable_login_form = true;
          disable_signout_menu = true;
        };
        "auth.basic".enabled = false;
        plugins.disable_plugins = "grafana-lokiexplore-app,grafana-metricsdrilldown-app,grafana-pyroscope-app,grafana-exploretraces-app";
        "auth.anonymous" = {
          enabled = true;
          org_role = "Admin";
          org_name = "Main Org.";
        };
      };
      provision = {
        enable = true;
        datasources.settings = {
          apiVersion = 1;
          deleteDatasources = [
            {
              name = "Prometheus";
              orgId = 1;
            }
          ];
          datasources = [
            {
              name = "VictoriaMetrics";
              type = "prometheus";
              url = "http://localhost:8428";
              isDefault = true;
              uid = "prometheus";
            }
            {
              name = "Loki";
              type = "loki";
              url = "http://${tailnet.vps.ip}:3100";
              uid = "loki";
              jsonData = {
                maxLines = 20000;
                timeout = 60;
              };
            }
          ];
        };
        dashboards.settings = {
          apiVersion = 1;
          providers = [
            {
              name = "mandragora";
              type = "file";
              disableDeletion = true;
              options.path = "${dashboardDir}";
            }
          ];
        };
      };
    };
  };
}
