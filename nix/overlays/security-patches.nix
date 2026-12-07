final: prev:

let
  inherit (prev) lib;

  ledger = import ../security-patches { inherit lib; };
  entries = ledger.load ../security-patches/entries prev.fetchpatch;

  patch = attr: entry:
    let
      inherit (ledger.status prev attr entry) state nixpkgsVersion;
      fixedIn = lib.concatStringsSep ", " entry.fixedIn;
    in
    if state == "missing" then ledger.fail attr "nixpkgs にこの属性がないか, 版を読めません。"
    else if state == "fixed" then
      ledger.fail attr ''
        nixpkgs の版 ${nixpkgsVersion} は fixedIn (${fixedIn}) で修正済みです。
        nix run .#prune-security-patches で項目を外してください。''
    else if state == "moved" then
      ledger.fail attr ''
        nixpkgs の版が ${nixpkgsVersion} に変わりました (パッチは ${entry.version} 向け, 修正は ${fixedIn})。
        修正が別の形で入っていれば項目を削除し, 入っていなければ version とパッチを見直してください。''
    else if ledger.unpatchableReason prev.${attr} != null then
      ledger.fail attr (ledger.unpatchableReason prev.${attr})
    else
      prev.${attr}.overrideAttrs (old: { patches = (old.patches or [ ]) ++ entry.patches; });
in
lib.mapAttrs patch entries
