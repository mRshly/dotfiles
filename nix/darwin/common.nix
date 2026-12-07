{ pkgs, username, userUid, ... }:

{
  imports = [
    ./homebrew.nix
    ./rex.nix
  ];

  nixpkgs.config.allowUnfree = true;
  nixpkgs.overlays = [ (import ../overlays/security-patches.nix) ];

  programs.fish.enable = true;

  environment.systemPackages = with pkgs; [
    vim
  ];

  # /Library/Fonts/Nix Fonts にコピーされる。版は flake.lock で固定され、
  # ホスト間で揃う。WezTerm と Ghostty が参照するファミリー名と対応させている。
  fonts.packages = with pkgs; [
    intel-one-mono # "Intel One Mono"（WezTerm と Ghostty の主フォント）
    hackgen-font # "HackGen Console"（Ghostty の日本語フォールバック）
    hackgen-nf-font # "HackGen Console NF"（WezTerm の日本語フォールバック）
    # "Symbols Nerd Font Mono"。WezTerm 同梱の版は古く、nvim-web-devicons の
    # 新しいグリフ（css の U+E6B8、yaml の U+E8EB など）を持たない。
    nerd-fonts.symbols-only
    noto-fonts-color-emoji # "Noto Color Emoji"
    noto-fonts-monochrome-emoji # "Noto Emoji"
  ];

  # users.knownUsers に含まれないユーザーの shell 設定は黙って無視される。
  users.knownUsers = [ username ];
  users.users.${username} = {
    uid = userUid;
    home = "/Users/${username}";
    shell = pkgs.fish;
  };

  # sudo の認証に Touch ID と Apple Watch を使う（/etc/pam.d/sudo_local に生成）。
  # システム設定の「Apple Watch でロック解除」自体は宣言的に設定できないため手動で有効にする。
  security.pam.services.sudo_local = {
    touchIdAuth = true;
    # Touch ID のない Mac（Mac mini など）でも Apple Watch で認証できるようにする。
    watchIdAuth = true;
    # herdr や tmux などのマルチプレクサ内でも認証できるようにする。
    reattach = true;
  };

  system.primaryUser = username;
}
