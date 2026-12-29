{ lib, pkgs, ... }:

{
  # nix-darwin gives these to bash only; zsh on the Mac needs aliases.zsh.
  environment.shellAliases = {
    neofetch = "fastfetch";
    top = "mtop";
  };

  environment.systemPackages =
    with pkgs;
    [
      git
      glab
      lazygit
      vim
      wget
      curl
      htop
      btop
      tree
      fastfetch
      cbonsai
      figlet
      hyperfine
      jq
      fx
      sops
      age
      openssh
      openssl
      less
      file
      unzip
      rtk
      claude-code
      cursor-cli
      python3Packages.docx2txt
    ]
    ++ lib.optional stdenv.hostPlatform.isLinux showmethekey
    ++ [
      swi-prolog
      (callPackage ../../pkgs/aescrypt.nix { })
      (callPackage ../../pkgs/mtop { })
    ];
}
