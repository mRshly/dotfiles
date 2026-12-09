# nixpkgs の pnpm_12 は 12.9.0 のまま更新が止まっている (NixOS/nixpkgs#569968)。
# pnpm 本体だけを新しい版に固定し, PATH に置く pnpm として使う。
#
# nixpkgs の pnpm / pnpm_12 は上書きしない。fetchPnpmDeps は既定で pkgs.pnpm を
# 使い, その固定出力のハッシュは pnpm の版で変わる。上書きすると pnpm で依存を
# 取得する nixpkgs のパッケージがキャッシュを外れ, ハッシュ不一致で壊れる。
#
# knownVulnerabilities は nixpkgs が 12.9.0 に付けるもので, この版には当たらない
# (NixOS/nixpkgs#599586 の CVE-2026-145650 は 12.10.0 で修正済み)。
# cargoPatches の webpki の更新は, 12.21.0 以降の Cargo.lock に含まれる。
#
# 版を上げるときは srcHash と cargoHash を lib.fakeHash にしてビルドし,
# エラーに出たハッシュで置き換える。
final: prev: {
  pnpm-pinned =
    (prev.pnpm_12.override {
      version = "12.26.0";
      srcHash = "sha256-2tfLwn9otsByuIEozksOVV9f7jcPhIkVveMd6CfkQdc=";
      cargoHash = "sha256-VIwECY9es+86zTHN6nI+E8AakBn+1aB1+U0jbcV2H88=";
      cargoPatches = [ ];
      knownVulnerabilities = [ ];
    }).overrideAttrs
      (old: {
        buildInputs = old.buildInputs ++ [ final.zstd ];
      });
}
