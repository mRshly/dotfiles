{
  description = "ShadowComet and ShadowMercury dotfiles";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    nix-darwin.url = "github:nix-darwin/nix-darwin/master";
    nix-darwin.inputs.nixpkgs.follows = "nixpkgs";
    home-manager.url = "github:nix-community/home-manager/master";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";

    # nvim-minimal のプラグイン
    noice-nvim = { url = "github:folke/noice.nvim/main"; flake = false; };
    nui-nvim = { url = "github:MunifTanjim/nui.nvim/main"; flake = false; };
    nvim-web-devicons = { url = "github:nvim-tree/nvim-web-devicons/master"; flake = false; };
    solarized-osaka-nvim = { url = "github:craftzdog/solarized-osaka.nvim/main"; flake = false; };
    which-key-nvim = { url = "github:folke/which-key.nvim/main"; flake = false; };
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
              home-manager.extraSpecialArgs = { inherit inputs username; };
              home-manager.users.${username} = import ./nix/home;
            }
          ];
        };
    in
    {
      apps = nixpkgs.lib.genAttrs [ "aarch64-darwin" "x86_64-linux" ] (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          app = { name, package, arguments, description }:
            let
              scripts = nixpkgs.lib.fileset.toSource {
                root = ./scripts;
                fileset = ./scripts + "/${package}";
              };
              runner = pkgs.writeShellApplication {
                inherit name;
                runtimeInputs = [ pkgs.git pkgs.python3 ];
                text = ''PYTHONPATH=${scripts} exec python3 -m ${package} ${arguments} "$@"'';
              };
            in
            {
              type = "app";
              program = "${runner}/bin/${name}";
              meta = { inherit description; };
            };
        in
        {
          update = app {
            name = "update";
            package = "flake_cooldown";
            arguments = "update";
            description = "Lock each input to its branch tip from seven days ago";
          };
          check-update = app {
            name = "check-update";
            package = "flake_cooldown";
            arguments = "check";
            description = "Check that changed inputs became branch tips seven days ago";
          };
          review-material = app {
            name = "review-material";
            package = "dotfiles_review";
            arguments = "material ${self}";
            description = "Collect the material for reviewing a pull request";
          };
          review = app {
            name = "review";
            package = "dotfiles_review";
            arguments = "review ${self}";
            description = "Review a pull request with an agent in a disposable sandbox";
          };
        });

      lib.reviewPackages = import ./nix/review/packages.nix;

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

      # nix flake check で docs/security.md と Home Manager の設定のずれを検出する。
      # Home Manager のモジュールは両ホスト共通なので片方で検査すれば足りる。
      checks.aarch64-darwin.package-manager-policy =
        import ./nix/checks/package-manager-policy.nix {
          pkgs = nixpkgs.legacyPackages.aarch64-darwin;
          inherit (nixpkgs) lib;
          hmConfig = self.darwinConfigurations.ShadowComet.config.home-manager.users.shadowcomet;
          doc = ./docs/security.md;
        };
    };
}
