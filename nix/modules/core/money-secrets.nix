{ lib, ... }:

{
  sops.secrets =
    lib.genAttrs
      [
        "evm/address"
        "rain/address"
        "lended/cdb"
      ]
      (_: {
        owner = "m";
      });
}
