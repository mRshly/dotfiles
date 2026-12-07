{ fetchpatch }:
{
  version = "12.9.0";
  fixedIn = [ "12.10.0" ];
  # pnpm は 1 本の系列だけを保守している。12.10.0 の修正は 12.11.0 以降にも入る。
  singleReleaseLine = true;
  # GHSA-jg5c-8mvg-5wph: global virtual store の slot のパスに, 依存の
  # package.json の version がそのまま使われ, ストアの外へ書き込める。
  # pnpm 自身のパッケージマネージャーの導入と runtime shim は, 設定に関わらず
  # global virtual store を有効にするため, enableGlobalVirtualStore = false では防げない。
  advisories = [ "CVE-2026-145650" ];
  patches = [
    (fetchpatch {
      name = "CVE-2026-145650.patch";
      url = "https://github.com/pnpm/pnpm/commit/6bfdae0fbb280b0774e1e8a2cf75932692e81cf8.patch";
      hash = "sha256-/5PD6uCEHXKHCk5PNKsF8FRngqxwyArBeVTsqzM7Njw=";
    })
  ];
}
