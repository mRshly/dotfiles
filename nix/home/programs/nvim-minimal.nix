{ inputs, pkgs, ... }:

let
  # nixpkgs の nvim-web-devicons は古く、CSS や YAML などのアイコンが欠けるか異なる。
  nvim-web-devicons = pkgs.vimUtils.buildVimPlugin {
    pname = "nvim-web-devicons";
    version = inputs.nvim-web-devicons.shortRev;
    src = inputs.nvim-web-devicons;
  };

  plugins = pkgs.vimUtils.packDir {
    nix.start = [
      nvim-web-devicons
      pkgs.vimPlugins.noice-nvim
      pkgs.vimPlugins.solarized-osaka-nvim
      pkgs.vimPlugins.which-key-nvim
    ];
  };
in
{
  # NVIM_APPNAME=nvim-minimal の Neovim が起動時に自動で読む場所。
  # 設定は chezmoi の private_dot_config/nvim-minimal で管理する。
  xdg.dataFile."nvim-minimal/site/pack/nix".source = "${plugins}/pack/nix";
}
