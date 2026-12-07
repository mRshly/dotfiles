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

      securityPatches = import ./nix/security-patches { inherit (nixpkgs) lib; };

      # 判定には overlay を当てない nixpkgs を使う。overlay は外せる項目で throw するため。
      # rev と nixpkgsNarHash で, 評価した木と nixpkgs が HEAD とその flake.lock の
      # ものかを prune-security-patches が確かめる。--override-input などで別の
      # nixpkgs を評価しても self.rev は変わらないため, 両方が要る。
      # legacyPackages は --impure のとき ~/.config/nixpkgs の overlay や設定を
      # 読むので, それらを空にして import する。
      securityPatchReport = pkgs:
        let
          target = import nixpkgs { system = "aarch64-darwin"; overlays = [ ]; config = { }; };
          entries = securityPatches.load ./nix/security-patches/entries target.fetchpatch;
        in
        pkgs.writeText "security-patch-report.json" (builtins.toJSON {
          rev = self.rev or null;
          nixpkgsNarHash = nixpkgs.narHash;
          entries = nixpkgs.lib.mapAttrs
            (attr: entry: securityPatches.status target attr entry
              // { inherit (entry) version fixedIn advisories; })
            entries;
        });
    in
    {
      apps = nixpkgs.lib.genAttrs [ "aarch64-darwin" "x86_64-linux" ] (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          app = name: description: script: args:
            let
              runner = pkgs.writeShellApplication {
                inherit name;
                runtimeInputs = [ pkgs.git pkgs.python3 ];
                text = ''exec python3 ${script} ${args} "$@"'';
              };
            in
            {
              type = "app";
              program = "${runner}/bin/${name}";
              meta = { inherit description; };
            };
        in
        {
          update = app "update" "Update flake.lock after a seven-day cooldown"
            ./scripts/flake-update.py "update";
          check-update = app "check-update" "Check the cooldown between two Git commits"
            ./scripts/flake-update.py "check";
          prune-security-patches = app "prune-security-patches"
            "Remove emergency security patches that the pinned nixpkgs already fixes"
            ./scripts/security-patches-prune.py "${securityPatchReport pkgs}";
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
          entries = securityPatches.load ./nix/security-patches/entries pkgs.fetchpatch;
        in
        pkgs.linkFarm "security-patches"
          (nixpkgs.lib.mapAttrs (attr: _: pkgs.${attr}) entries);

      checks.aarch64-darwin.security-patches-ledger =
        import ./nix/checks/security-patches-ledger.nix {
          pkgs = nixpkgs.legacyPackages.aarch64-darwin;
          inherit (nixpkgs) lib;
        };
    };
}
