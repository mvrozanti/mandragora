{
  instance,
  disk,
  nic,
}:

let
  inst = ''instance="${instance}"'';
in
{
  cpuBusy = "100 - (avg(rate(node_cpu_seconds_total{${inst},mode=\"idle\"}[5m])) * 100)";
  iowait = "avg(rate(node_cpu_seconds_total{${inst},mode=\"iowait\"}[5m])) * 100";
  loadPc = "node_load1{${inst}} / count(node_cpu_seconds_total{${inst},mode=\"idle\"}) * 100";
  diskUtil = "rate(node_disk_io_time_seconds_total{${inst},device=\"${disk}\"}[5m]) * 100";
  diskRead = "rate(node_disk_read_bytes_total{${inst},device=\"${disk}\"}[5m])";
  diskWrite = "rate(node_disk_written_bytes_total{${inst},device=\"${disk}\"}[5m])";
  memUsed = "(1 - (node_memory_MemAvailable_bytes{${inst}} / node_memory_MemTotal_bytes{${inst}})) * 100";
  memAvail = "node_memory_MemAvailable_bytes{${inst}} / 1024^3";
  memTotal = "node_memory_MemTotal_bytes{${inst}} / 1024^3";
  swapUsed = "(node_memory_SwapTotal_bytes{${inst}} - node_memory_SwapFree_bytes{${inst}}) / 1024^3";
  swapOut = "rate(node_vmstat_pswpout{${inst}}[5m])";
  swapIn = "rate(node_vmstat_pswpin{${inst}}[5m])";
  majflt = "rate(node_vmstat_pgmajfault{${inst}}[5m])";
  psiIo = "rate(node_pressure_io_waiting_seconds_total{${inst}}[5m]) * 100";
  psiMem = "rate(node_pressure_memory_waiting_seconds_total{${inst}}[5m]) * 100";
  psiCpu = "rate(node_pressure_cpu_waiting_seconds_total{${inst}}[5m]) * 100";
  procsBlocked = "node_procs_blocked{${inst}}";
  procsRunning = "node_procs_running{${inst}}";
  load1 = "node_load1{${inst}}";
  uptime = "time() - node_boot_time_seconds{${inst}}";
  rx = "rate(node_network_receive_bytes_total{${inst},device=\"${nic}\"}[5m])";
  tx = "rate(node_network_transmit_bytes_total{${inst},device=\"${nic}\"}[5m])";
  rxToday = "sum(increase(node_network_receive_bytes_total{${inst},device=\"${nic}\"}[24h]))";
  txToday = "sum(increase(node_network_transmit_bytes_total{${inst},device=\"${nic}\"}[24h]))";
  gpuUtil = "nvidia_smi_utilization_gpu_ratio{${inst}} * 100";
  # utilization_memory_ratio is how busy the memory bus is, not how full the memory is
  gpuMem = "nvidia_smi_memory_used_bytes{${inst}} / nvidia_smi_memory_total_bytes{${inst}} * 100";
  cpuTemps = "(node_hwmon_temp_celsius{${inst}} * on(instance, chip) group_left node_hwmon_chip_names{${inst},chip_name=\"k10temp\"}) * on(instance, chip, sensor) group_left(label) node_hwmon_sensor_label{${inst}}";
  cpuTemp = "node_hwmon_temp_celsius{${inst}} * on(instance, chip, sensor) group_left node_hwmon_sensor_label{${inst},label=\"Tctl\"}";
  gpuTemp = "nvidia_smi_temperature_gpu{${inst}}";
  gpuPower = "nvidia_smi_power_draw_watts{${inst}}";
  rootFree = "node_filesystem_avail_bytes{${inst},mountpoint=\"/\"}";
  rootSize = "node_filesystem_size_bytes{${inst},mountpoint=\"/\"}";
  # shared with the phone metrics manifest; keep these identical to the Grafana dashboard targets
  cpuByMode = "avg by (mode) (rate(node_cpu_seconds_total{${inst},mode!~\"idle|guest|guest_nice\"}[5m])) * 100";
  # topk_max ranks over the whole window; plain topk re-ranks at every step and returns the union, up to 90 series
  namedCpu = "topk_max(10, sum by (groupname) (rate(namedprocess_namegroup_cpu_seconds_total{${inst}}[5m])) * 100)";
  namedMem = "topk_max(10, sum by (groupname) (namedprocess_namegroup_memory_bytes{${inst},memtype=\"resident\"}))";
  namedSwap = "topk_max(10, sum by (groupname) (namedprocess_namegroup_memory_bytes{${inst},memtype=\"swapped\"}))";
  namedMajflt = "topk_max(10, sum by (groupname) (rate(namedprocess_namegroup_major_page_faults_total{${inst}}[5m])))";
  namedWrite = "topk_max(10, sum by (groupname) (rate(namedprocess_namegroup_write_bytes_total{${inst}}[5m])))";
  ebpfRx = "topk_max(10, rate(ebpf_exporter_cgroup_wan_tcp_recv_bytes_total{${inst}}[5m]))";
  ebpfTx = "topk_max(10, rate(ebpf_exporter_cgroup_wan_tcp_send_bytes_total{${inst}}[5m]))";
  dirSize = "topk_max(10, abs(delta(dirsize_bytes{${inst}}[5m])))";
  dirCount = "topk_max(10, abs(delta(dir_inode_count{${inst}}[5m])))";
}
