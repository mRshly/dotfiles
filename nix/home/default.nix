{ username, ... }:

{
  imports = [
    ./packages.nix
    ./programs/direnv.nix
    ./programs/fish.nix
    ./programs/fish-completions.nix
    ./programs/git.nix
    ./programs/nvim-minimal.nix
    ./programs/package-managers.nix
  ];

  home.username = username;
  home.homeDirectory = "/Users/${username}";
  home.stateVersion = "26.05";

  # macOS では man-db パッケージを使わないため、キャッシュ生成も行わない。
  programs.man.generateCaches = false;
  programs.home-manager.enable = true;
}
