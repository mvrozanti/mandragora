{
  description = "Mandragora NixOS - The Second Skin";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";

    # waybar comes from here because its local patch (drawer toggle) stopped
    # applying in December 2026. Drop it once its patch is rebased. vicinae's
    # dmenu-icons patch was rebased onto 0.30.1, so vicinae tracks nixpkgs again
    # and must stay on the same Qt as the rest of the system (a frozen Qt left it
    # unable to load the platform-theme plugin, which broke every icon).
    nixpkgs-frozen.url = "github:nixos/nixpkgs/c59305bab2065cfecc4944690d9eedbb56f3a9fa";

    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    sops-nix = {
      url = "github:Mic92/sops-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    impermanence.url = "github:nix-community/impermanence";

    nixos-generators = {
      url = "github:nix-community/nixos-generators";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    nixos-wsl = {
      url = "github:nix-community/NixOS-WSL";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    nix-darwin = {
      url = "github:nix-darwin/nix-darwin";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    pi = {
      url = "github:earendil-works/pi/stable";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    ags = {
      url = "github:aylur/ags";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    claude-progressbar = {
      url = "github:mvrozanti/claude-progressbar";
      flake = false;
    };

    android-nixpkgs = {
      url = "github:tadfisher/android-nixpkgs";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    {
      self,
      nixpkgs,
      home-manager,
      sops-nix,
      impermanence,
      nixos-generators,
      nixos-wsl,
      nix-darwin,
      ...
    }@inputs:
    let
      system = "x86_64-linux";
      inherit (nixpkgs) lib;

      hostsDir = ./nix/hosts;

      autoHostNames = builtins.attrNames (
        lib.filterAttrs (
          name: type:
          type == "directory"
          && builtins.pathExists (hostsDir + "/${name}/default.nix")
          && name != "mandragora-usb"
          && name != "mandragora-vps"
          && name != "mandragora-wsl"
          && name != "mandragora-macos"
        ) (builtins.readDir hostsDir)
      );

      sharedModules = [
        ./nix/modules/shared/profile.nix
        ./nix/modules/shared/common-packages.nix
        ./nix/modules/shared/zsh.nix
        ./nix/modules/shared/nvim.nix
        (
          let
            rev = self.rev or self.dirtyRev or "dirty";
          in
          {
            system.configurationRevision = rev;
            system.systemBuilderCommands = "echo -n '${rev}' > $out/git-revision";
          }
        )
      ];

      mkSystem =
        name:
        nixpkgs.lib.nixosSystem {
          inherit system;
          specialArgs = { inherit inputs; };
          modules =
            sharedModules
            ++ [
              (hostsDir + "/${name}/default.nix")
              home-manager.nixosModules.home-manager
              sops-nix.nixosModules.sops
              impermanence.nixosModules.impermanence
            ]
            ++ lib.optional (builtins.pathExists (hostsDir + "/${name}/hardware-configuration.nix")) (
              hostsDir + "/${name}/hardware-configuration.nix"
            );
        };

      autoConfigs = lib.genAttrs autoHostNames mkSystem;
    in
    {
      nixosConfigurations = autoConfigs // {
        mandragora-wsl = nixpkgs.lib.nixosSystem {
          inherit system;
          specialArgs = { inherit inputs; };
          modules = sharedModules ++ [
            ./nix/hosts/mandragora-wsl/default.nix
            home-manager.nixosModules.home-manager
            nixos-wsl.nixosModules.default
          ];
        };

        mandragora-usb = nixpkgs.lib.nixosSystem {
          inherit system;
          specialArgs = { inherit inputs; };
          modules = sharedModules ++ [
            ./nix/hosts/mandragora-usb/default.nix
            "${nixpkgs}/nixos/modules/profiles/installation-device.nix"
            sops-nix.nixosModules.sops
            {
              fileSystems."/" = lib.mkDefault {
                device = "/dev/disk/by-label/nixos";
                fsType = "ext4";
              };
              boot.loader.grub.enable = lib.mkDefault false;
              boot.loader.systemd-boot.enable = lib.mkDefault true;
              boot.loader.efi.canTouchEfiVariables = lib.mkDefault false;
            }
          ];
        };
      };

      darwinConfigurations.mandragora-macos = nix-darwin.lib.darwinSystem {
        specialArgs = { inherit inputs; };
        modules = sharedModules ++ [
          ./nix/hosts/mandragora-macos/default.nix
          home-manager.darwinModules.home-manager
        ];
      };

      packages.${system}.usbImage = nixos-generators.nixosGenerate {
        inherit system;
        format = "raw-efi";
        modules = sharedModules ++ [
          ./nix/hosts/mandragora-usb/default.nix
          sops-nix.nixosModules.sops
        ];
      };

      devShells.${system} = {
        watch = nixpkgs.legacyPackages.${system}.mkShell {
          packages = [
            (nixpkgs.legacyPackages.${system}.python312.withPackages (
              ps: with ps; [
                fastapi
                httpx
                uvicorn
                pytest
              ]
            ))
          ];
        };

        phone =
          let
            pkgs = nixpkgs.legacyPackages.${system};
            androidSdk = inputs.android-nixpkgs.sdk.${system} (
              sdkPkgs: with sdkPkgs; [
                cmdline-tools-latest
                build-tools-35-0-0
                platform-tools
                platforms-android-35
                emulator
                system-images-android-35-google-apis-x86-64
              ]
            );
            sdkRoot = "${androidSdk}/share/android-sdk";
            quality = pkgs.python3.withPackages (ps: [
              ps.aiohttp
              ps.claude-agent-sdk
              ps.httpx
              ps.pytest
              ps.pytest-cov
            ]);
          in
          pkgs.mkShell {
            packages = [
              androidSdk
              pkgs.jdk21
              quality
              pkgs.ruff
              pkgs.basedpyright
              pkgs.detekt
              pkgs.notmuch
            ];
            ANDROID_HOME = sdkRoot;
            ANDROID_SDK_ROOT = sdkRoot;
            JAVA_HOME = "${pkgs.jdk21}";
            GRADLE_OPTS = "-Dorg.gradle.project.android.aapt2FromMavenOverride=${sdkRoot}/build-tools/35.0.0/aapt2";
            MANDRAGORA_DESKTOP_IP =
              (builtins.fromJSON (builtins.readFile ./nix/snippets/tailnet.json)).desktop.ip;
          };
      };

      apps.${system}.refiner = {
        type = "app";
        program = "${
          (import ./nix/pkgs/refiner/default.nix {
            pkgs = nixpkgs.legacyPackages.${system};
            usbImage = self.packages.${system}.usbImage;
          })
        }/bin/refiner";
      };

      formatter.${system} = nixpkgs.legacyPackages.${system}.nixfmt;

      checks.${system} =
        let
          guards = import ./nix/modules/shared/build-checks.nix {
            inherit self nixpkgs system;
          };
        in
        {
          usb-closure-size = guards.closureSizeGuard;
          profile-eval = guards.profileEvalGuard;
          usb-sops-key = guards.sopsKeyGuard;
          hyprland-config = guards.hyprlandConfigGuard;
          usb-install-bats = guards.usbInstallBatsGuard;
          tmux-cmdpick = (nixpkgs.legacyPackages.${system}.callPackage ./nix/pkgs/tmux-cmdpick { }).tests;
          mtop = (nixpkgs.legacyPackages.${system}.callPackage ./nix/pkgs/mtop { }).tests;
          memory-guard = import ./nix/tests/memory-guard.nix { pkgs = nixpkgs.legacyPackages.${system}; };
          port-guard-boot = import ./nix/tests/port-guard-boot.nix {
            pkgs = nixpkgs.legacyPackages.${system};
          };
          tmux-dirpick = (nixpkgs.legacyPackages.${system}.callPackage ./nix/pkgs/tmux-dirpick { }).tests;
        };

      homeConfigurations."m@mandragora-vps" = home-manager.lib.homeManagerConfiguration {
        pkgs = import nixpkgs {
          system = "aarch64-linux";
          config.allowUnfree = true;
          overlays = [
            (_final: prev: {
              claude-code = prev.callPackage ./nix/pkgs/claude-code/default.nix { };
            })
          ];
        };
        modules = [ ./nix/hosts/mandragora-vps/home.nix ];
      };
    };
}
