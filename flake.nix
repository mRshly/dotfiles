{
  description = "ShadowComet and ShadowMercury dotfiles";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    nix-darwin.url = "github:nix-darwin/nix-darwin";
    nix-darwin.inputs.nixpkgs.follows = "nixpkgs";
    home-manager.url = "github:nix-community/home-manager";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs = inputs@{ self, nixpkgs, nix-darwin, home-manager, ... }:
    let
      mkDarwinConfiguration = { hostModule, username, userUid }:
        nix-darwin.lib.darwinSystem {
          system = "aarch64-darwin";
          specialArgs = { inherit inputs username userUid; };
          modules = [
            ./nix/darwin/common.nix
            hostModule
            home-manager.darwinModules.home-manager
            {
              home-manager.useGlobalPkgs = true;
              home-manager.useUserPackages = true;
              # 既存ファイルと衝突しても activation を中断せず退避させる。
              # 未設定だと 1 ファイルの衝突で以降の home files が全て
              # 配置されないまま黙って終わる。
              home-manager.backupFileExtension = "hm-bak";
              home-manager.extraSpecialArgs = { inherit username; };
              home-manager.users.${username} = import ./nix/home;
            }
          ];
        };
    in
    {
      apps = nixpkgs.lib.genAttrs [ "aarch64-darwin" "x86_64-linux" ] (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          app = name: command: description:
            let
              runner = pkgs.writeShellApplication {
                inherit name;
                runtimeInputs = [ pkgs.git pkgs.python3 ];
                text = ''exec python3 ${./scripts/flake-update.py} ${command} "$@"'';
              };
            in
            {
              type = "app";
              program = "${runner}/bin/${name}";
              meta = { inherit description; };
            };
        in
        {
          update = app "update" "update" "Update flake.lock after a seven-day cooldown";
          check-update = app "check-update" "check" "Check the cooldown between two Git commits";
        });

      darwinConfigurations = {
        ShadowComet = mkDarwinConfiguration {
          hostModule = ./nix/hosts/ShadowComet;
          username = "shadowcomet";
          userUid = 501;
        };

        ShadowMercury = mkDarwinConfiguration {
          hostModule = ./nix/hosts/ShadowMercury;
          username = "shadowmercury";
          userUid = 501;
        };
      };

      # nix flake check で README と Home Manager の設定のずれを検出する。
      # Home Manager のモジュールは両ホスト共通なので片方で検査すれば足りる。
      checks.aarch64-darwin.package-manager-policy =
        import ./nix/checks/package-manager-policy.nix {
          pkgs = nixpkgs.legacyPackages.aarch64-darwin;
          inherit (nixpkgs) lib;
          hmConfig = self.darwinConfigurations.ShadowComet.config.home-manager.users.shadowcomet;
          readme = ./README.md;
        };

      # 緊急パッチの対象がシステムの閉包から外れても, 版の追従漏れや
      # パッチの適用失敗を nix flake check で検出する。
      checks.aarch64-darwin.security-patches =
        let
          pkgs = self.darwinConfigurations.ShadowComet.pkgs;
          entries = import ./nix/security-patches.nix { inherit (pkgs) fetchpatch; };
        in
        pkgs.linkFarm "security-patches"
          (nixpkgs.lib.mapAttrs (attr: _: pkgs.${attr}) entries);
    };
}
