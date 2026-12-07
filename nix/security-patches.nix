# 上流の修正が nixpkgs のチャンネルに届くまでの間だけ当てる緊急パッチ。
# flake.lock を動かさないので, 7 日のクールダウンを弱めずに修正を入れられる。
# 手順と外す条件は README の "Emergency security patches" を参照。
#
# キーは nixpkgs のトップレベルの属性名。各エントリの契約は
# nix/overlays/security-patches.nix が評価時に検査する。
#
# foo = {
#   version = "1.2.3";
#   advisories = [ "CVE-2026-0001" ];
#   patches = [
#     (fetchpatch {
#       name = "CVE-2026-0001.patch";
#       url = "https://github.com/upstream/foo/commit/<sha>.patch";
#       hash = "sha256-...";
#     })
#   ];
# };
{ fetchpatch }:

{
}
