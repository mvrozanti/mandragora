{
  config,
  pkgs,
  lib,
  ...
}:

let
  rpcUser = "m";
  rpcPasswordHMAC = "b18e46fb5dc3569e007eb1d91d4d457a$7675ed852f946c3a000d36c6434c559f2fb588814dd1959302e96d65cbaa19e9";
  bitcoinCli = pkgs.writeShellScriptBin "bitcoin-cli-m" ''
    exec ${pkgs.bitcoind}/bin/bitcoin-cli \
      -rpcconnect=127.0.0.1 \
      -rpcport=8332 \
      -rpcuser=${rpcUser} \
      -stdinrpcpass \
      "$@" < ${config.sops.secrets."bitcoin/rpc_password".path}
  '';
  execLine = argv: lib.replaceStrings [ "$" ] [ "$$" ] (lib.escapeShellArgs argv);
  bitcoindArgs = [
    "-datadir=/persistent/bitcoin"
    "-pid=/persistent/bitcoin/bitcoind.pid"
    "-prune=550"
    "-dbcache=1000" # must stay well under MemoryHigh: the mempool and the block index come on top
    "-server"
    "-par=1"
    "-rpcauth=${rpcUser}:${rpcPasswordHMAC}"
  ];
in
{
  sops.secrets."bitcoin/jade_xpub" = {
    owner = "m";
    mode = "0400";
  };
  sops.secrets."bitcoin/electrum_xpub1" = {
    owner = "m";
    mode = "0400";
  };
  sops.secrets."bitcoin/electrum_xpub2" = {
    owner = "m";
    mode = "0400";
  };
  sops.secrets."bitcoin/electrum_xpub3" = {
    owner = "m";
    mode = "0400";
  };
  sops.secrets."bitcoin/lended_sats" = {
    sopsFile = ../../../secrets/btc-lended.yaml;
    owner = "m";
    mode = "0400";
  };

  # btc-wealth-flow reads config.services.bitcoind.main.rpc.users.m.passwordHMAC
  # for its own scan node's -rpcauth. Keep that option set but enable=false so
  # no SYSTEM bitcoind unit is created (the user unit above is the real node).
  services.bitcoind.main = {
    enable = false;
    rpc.users.${rpcUser}.passwordHMAC = rpcPasswordHMAC;
  };

  # The disabled NixOS module above would have created this; bitcoind refuses to
  # start without it.
  systemd.tmpfiles.rules = [ "d /persistent/bitcoin 0770 m users - -" ];

  # A user service so that starting and stopping the node never needs sudo.
  # Started by hand: `systemctl --user start bitcoind-main`.
  systemd.user.services.bitcoind-main = {
    description = "Bitcoin daemon (pruned mainnet node)";
    unitConfig.ConditionUser = "m";
    serviceConfig = {
      ExecStart = execLine ([ "${pkgs.bitcoind}/bin/bitcoind" ] ++ bitcoindArgs);
      Restart = "on-failure";
      RestartSec = "10s";
      TimeoutStopSec = "10min";
      MemoryHigh = "4G";
      MemoryMax = "5G";
      MemorySwapMax = "0";
    };
  };

  environment.systemPackages = [ bitcoinCli ];
}
