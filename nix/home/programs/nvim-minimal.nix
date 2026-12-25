{ inputs, pkgs, ... }:

let
  fromInput = name: pkgs.vimUtils.buildVimPlugin {
    pname = name;
    version = inputs.${name}.shortRev;
    src = inputs.${name};
    # 読み込みの検査は、依存や任意の連携先がそろわないモジュールで失敗する。
    doCheck = false;
  };

  plugins = pkgs.vimUtils.packDir {
    nix.start = map fromInput [
      "noice-nvim"
      "nui-nvim" # noice が使う
      "nvim-web-devicons" # ロゴ風の絵柄なので mini.icons ではなくこちらを選んだ
      "solarized-osaka-nvim"
      "which-key-nvim"
    ];
  };
in
{
  # NVIM_APPNAME=nvim-minimal の Neovim が起動時に自動で読む場所。
  # 設定は chezmoi の private_dot_config/nvim-minimal で管理する。
  xdg.dataFile."nvim-minimal/site/pack/nix".source = "${plugins}/pack/nix";
}
