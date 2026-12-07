final: prev:

let
  inherit (prev) lib;

  entries = import ../security-patches.nix { inherit (prev) fetchpatch; };

  fail = attr: message: throw "nix/security-patches.nix の ${attr}: ${message}";

  # vulnix はパッチ名に含まれる CVE ID を修正済みとみなす。名前で結び付けておくと,
  # パッチを当てた advisory だけが vulnix-scan の通知から消える。
  unpatchedAdvisories = entry:
    lib.filter (cve: !lib.any (p: lib.hasInfix cve p.name) entry.patches) entry.advisories;

  patch = attr: entry:
    let
      pkg = prev.${attr} or (fail attr "nixpkgs にこの属性がありません。");
    in
    if entry.advisories == [ ] then fail attr "advisories が空です。"
    else if entry.patches == [ ] then fail attr "patches が空です。"
    else if unpatchedAdvisories entry != [ ] then
      fail attr "${lib.concatStringsSep ", " (unpatchedAdvisories entry)} を名前に含むパッチがありません。"
    else if pkg.version != entry.version then
      fail attr ''
        nixpkgs の版が ${pkg.version} に変わりました (パッチは ${entry.version} 向け)。
        修正が含まれていればエントリを削除し, 含まれていなければ version とパッチを見直してください。''
    else
      pkg.overrideAttrs (old: { patches = (old.patches or [ ]) ++ entry.patches; });
in
lib.mapAttrs patch entries
