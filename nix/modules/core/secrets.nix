{
  config,
  lib,
  pkgs,
  ...
}:

let
  oracleHostsInject = pkgs.writeShellApplication {
    name = "oracle-hosts-inject";
    runtimeInputs = with pkgs; [
      coreutils
      gnused
    ];
    text = builtins.readFile ../../../.local/bin/oracle-hosts-inject.sh;
  };
in
{
  # `sss set` writes one file per secret, because adding to secrets.yaml needs
  # the private key and a new file needs only the public one. That file wins.
  options.sops.secrets = lib.mkOption {
    type = lib.types.attrsOf (
      lib.types.submodule (
        { name, ... }:
        let
          own = ../../../secrets/store + "/${name}.yaml";
        in
        {
          config = lib.mkIf (builtins.pathExists own) { sopsFile = lib.mkDefault own; };
        }
      )
    );
  };

  config.sops = {
    defaultSopsFile = ../../../secrets/secrets.yaml;
    defaultSopsFormat = "yaml";

    age = {
      keyFile = "/persistent/secrets/keys.txt";
      generateKey = false;
    };

    secrets = {
      "user/password" = {
        neededForUsers = true;
      };
      "weather/api_key" = {
        mode = "0444";
      };
      "oracle/ip" = {
        owner = "m";
        mode = "0400";
      };
      "huggingface/read_token" = {
        owner = "m";
        mode = "0400";
      };
      "circleci/api_key" = {
        owner = "m";
        mode = "0400";
      };
      "github/personal_access_token" = {
        owner = "m";
        mode = "0400";
      };
      "perception/telegram_bot_key" = {
        owner = "m";
        mode = "0400";
      };
      "perception/twitch_client_id" = {
        owner = "m";
        mode = "0400";
      };
      "perception/twitch_client_secret" = {
        owner = "m";
        mode = "0400";
      };
      "private/api_key" = {
        owner = "m";
        mode = "0400";
      };
      "private/bot_key" = {
        owner = "m";
        mode = "0400";
      };
      "grafana/secret_key" = {
        owner = "grafana";
        mode = "0400";
        restartUnits = [ "grafana.service" ];
      };
      "firefox/developer_hub_key" = {
        owner = "m";
        mode = "0400";
      };
      "pluggy/client_secret" = {
        owner = "m";
        mode = "0400";
      };
      "etherscan/api_key" = {
        owner = "m";
        mode = "0400";
      };
      "deepseek/api_key" = {
        owner = "m";
        mode = "0400";
      };
      "civitai/key" = {
        owner = "m";
        mode = "0400";
      };
      "bitcoin/rpc_password" = {
        owner = "m";
        mode = "0400";
      };
    };

    templates."hosts-oracle" = {
      content = "${config.sops.placeholder."oracle/ip"} oracle\n";
      mode = "0444";
    };
  };

  config.users.users.m.hashedPasswordFile = config.sops.secrets."user/password".path;

  config.system.activationScripts.oracle-in-hosts = {
    text = "${oracleHostsInject}/bin/oracle-hosts-inject";
    deps = [ "setupSecrets" ];
  };
}
