{ lib, ... }:

{
  sops.secrets =
    lib.genAttrs
      [
        "binance/api_key"
        "binance/secret_key"
      ]
      (_: {
        owner = "m";
      });
}
