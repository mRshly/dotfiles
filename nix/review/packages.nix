lock:
let
  nixpkgs = builtins.fetchTree (builtins.fromJSON lock).nodes.nixpkgs.locked;
  pkgs = import nixpkgs {
    system = "aarch64-darwin";
    config.allowUnfree = true;
    overlays = [ ];
  };
  inherit (pkgs) lib;
  definitionFile = position:
    lib.head (lib.splitString ":" (lib.removePrefix "${nixpkgs}/" position));
  githubRepository = url:
    let parts = builtins.match "https://github\\.com/([^/]+)/([^/#?]+).*" url;
    in if parts == null then null else lib.concatStringsSep "/" (map (lib.removeSuffix ".git") parts);
  upstream = package:
    let
      source = package.src or { };
      urls = lib.filter lib.isString [ (source.url or null) (package.meta.changelog or null) (package.meta.homepage or null) ];
    in
    if source ? owner && source ? repo
    then "${source.owner}/${source.repo}"
    else lib.findFirst (repository: repository != null) null (map githubRepository urls);
  describe = package:
    let definition = package.unwrapped or package;
    in {
      name = package.pname or package.name;
      version = package.version or "";
      file = definitionFile definition.meta.position;
      upstream = upstream definition;
    };
in
map describe (import ../home/packages.nix { inherit pkgs; }).home.packages
