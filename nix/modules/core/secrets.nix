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
  # Every secret has its own file in secrets/store, because adding to a shared
  # one needs the private key and a new file needs only the public one. The rest,
  # in secrets.yaml, are the ones a wrong value would lock the operator out with.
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

    secrets =
      lib.genAttrs
        [
          "oracle/ip"
          "huggingface/read_token"
          "circleci/api_key"
          "github/personal_access_token"
          "perception/telegram_bot_key"
          "perception/twitch_client_id"
          "perception/twitch_client_secret"
          "private/api_key"
          "private/bot_key"
          "firefox/developer_hub_key"
          "pluggy/client_secret"
          "etherscan/api_key"
          "deepseek/api_key"
          "civitai/key"
          "bitcoin/rpc_password"
        ]
        (_: {
          owner = "m";
        })
      // {
        "user/password" = {
          neededForUsers = true;
        };
        "weather/api_key" = {
          mode = "0444";
        };
        "grafana/secret_key" = {
          owner = "grafana";
          restartUnits = [ "grafana.service" ];
        };
      };

    templates."hosts-oracle" = {
      content = "${config.sops.placeholder."oracle/ip"} oracle\n";
      mode = "0444";
    };
  };

  # docs/secrets.md promises this; sops as root runs any command, so a rule for
  # it is a root shell as well as every secret.
  config.assertions = [
    {
      assertion =
        !lib.any (line: builtins.match ".*NOPASSWD:.*(sops|sss|ALL).*" line != null) (
          lib.splitString "\n" config.security.sudo.configFile
        );
      message = "a passwordless sudo rule reaches sops: decrypting must ask for the operator password";
    }
  ];

  config.users.users.m.hashedPasswordFile = config.sops.secrets."user/password".path;

  config.system.activationScripts.oracle-in-hosts = {
    text = "${oracleHostsInject}/bin/oracle-hosts-inject";
    deps = [ "setupSecrets" ];
  };
}
