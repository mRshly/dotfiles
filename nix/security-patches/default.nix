# 上流の修正が nixpkgs のチャンネルに届くまでの間だけ当てる緊急パッチの台帳。
# flake.lock を動かさないので, 7 日のクールダウンを弱めずに修正を入れられる。
# 手順と外す条件は README の "Emergency security patches" を参照。
#
# 項目は entries/<attr>.nix に 1 つずつ置く。<attr> は nixpkgs のトップレベルの
# 属性名。1 項目を 1 ファイルにしておくと, 外すのがファイルの削除だけで済み,
# prune-security-patches が Nix の式を書き換えずに済む。
#
# 外してよいかの判定 (status) はこのファイルにだけ書く。overlay と
# prune-security-patches はどちらもこの結果を使う。
{ lib }:

let
  fields = [ "version" "fixedIn" "advisories" "patches" ];
  cvePattern = "CVE-[0-9]{4}-[0-9]{4,}";

  fail = attr: message: throw "nix/security-patches/entries/${attr}.nix: ${message}";

  # vulnix はパッチ名から CVE ID を抜き出し, 一致したものを修正済みとみなす。
  # 部分文字列で照合すると CVE-2026-1234 が CVE-2026-12345.patch に一致してしまう。
  cvesIn = name: lib.flatten (builtins.filter builtins.isList (builtins.split "(${cvePattern})" name));
  unpatchedAdvisories = entry:
    let named = lib.concatMap (p: cvesIn p.name) entry.patches;
    in lib.filter (id: !builtins.elem id named) entry.advisories;

  # 自動で外すのは, 数字を . で区切っただけの版で, fixedIn のどれかと同じ
  # リリース系列 (最後の要素を除いた部分が要素数まで一致) にあり, その版以上の
  # ときだけ。プレリリースや別の系列の新しい版は, 修正を含むとは限らないので
  # 人が見直す。lib.splitVersion は - を捨てるので, 形の検査には使わない。
  isNumeric = version: builtins.match "[0-9]+(\\.[0-9]+)*" version != null;
  seriesOf = version: lib.init (lib.splitString "." version);
  fixedBy = fixed: version:
    isNumeric version && seriesOf version == seriesOf fixed && lib.versionAtLeast version fixed;
  isFixed = entry: version: lib.any (fixed: fixedBy fixed version) entry.fixedIn;

  validate = attr: entry:
    let
      names = builtins.attrNames entry;
      missing = lib.subtractLists names fields;
      unknown = lib.subtractLists fields names;
      malformedAdvisories = lib.filter (id: builtins.match cvePattern id == null) entry.advisories;
    in
    if missing != [ ] then fail attr "${lib.concatStringsSep ", " missing} がありません。"
    else if unknown != [ ] then fail attr "未知の項目 ${lib.concatStringsSep ", " unknown} があります。"
    else if !builtins.isString entry.version then fail attr "version は文字列にしてください。"
    else if !builtins.isList entry.fixedIn || entry.fixedIn == [ ] then
      fail attr "fixedIn は修正を含む版を 1 つ以上並べたリストにしてください。"
    else if !lib.all (v: builtins.isString v && isNumeric v) entry.fixedIn then
      fail attr "fixedIn の版は数字と . だけで書いてください。"
    else if entry.advisories == [ ] then fail attr "advisories が空です。"
    else if malformedAdvisories != [ ] then
      fail attr "${lib.concatStringsSep ", " malformedAdvisories} は CVE ID ではありません。"
    else if entry.patches == [ ] then fail attr "patches が空です。"
    else if unpatchedAdvisories entry != [ ] then
      fail attr "${lib.concatStringsSep ", " (unpatchedAdvisories entry)} を名前に含むパッチがありません。"
    else if isFixed entry entry.version then
      fail attr "version (${entry.version}) は fixedIn の版で修正済みです。"
    else entry;

  load = dir: fetchpatch:
    let
      files = lib.filterAttrs (name: type: type == "regular" && lib.hasSuffix ".nix" name)
        (builtins.readDir dir);
    in
    lib.mapAttrs'
      (name: _:
        let attr = lib.removeSuffix ".nix" name;
        in lib.nameValuePair attr (validate attr (import (dir + "/${name}") { inherit fetchpatch; })))
      files;

  # 削除されたパッケージは, 属性としては残り, 参照すると throw する別名になることがある。
  versionOf = pkgs: attr:
    let
      found = builtins.tryEval (
        let pkg = pkgs.${attr};
        in if pkg ? version && builtins.isString pkg.version then pkg.version else throw attr);
    in
    if pkgs ? ${attr} && found.success then found.value else null;

  # pkgs には overlay を当てる前の nixpkgs を渡す。
  #   active : nixpkgs の版が version と同じ。パッチを当てる。
  #   fixed  : nixpkgs の版が fixedIn で修正済み。項目を外してよい。
  #   moved  : 版が変わったが, 修正済みとは判定できない。人が見直す。
  #   missing: 属性がないか, 版を読めない。人が見直す。
  status = pkgs: attr: entry:
    let version = versionOf pkgs attr;
    in {
      state =
        if version == null then "missing"
        else if isFixed entry version then "fixed"
        else if version == entry.version then "active"
        else "moved";
      nixpkgsVersion = version;
    };
in
{
  inherit fail validate load status;
}
