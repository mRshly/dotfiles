# かわせみ 4 のローマ字入力への切り替えを、入力中のアプリに直接伝える修正
# (laishulu/macism#38) を含む版。4.0.0 には入っていない。
# nixpkgs の macism がこの修正を含んだら、このファイルを消して戻す。
{ macism, fetchFromGitHub }:

macism.overrideAttrs {
  version = "4.0.0-unstable-2026-12-06";
  src = fetchFromGitHub {
    owner = "laishulu";
    repo = "macism";
    rev = "11f46e6b78410258708fce2eae9f959a2e343a90";
    hash = "sha256-jVc4BkPywoIfFWlTVhbcZmmmf9Dezdj1TZ5qUJcO2nQ=";
  };
  patches = [ ];
  preVersionCheck = "version=4.0.0";
}
