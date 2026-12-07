{ config, pkgs, ... }:

let
  logFile = "${config.home.homeDirectory}/Library/Logs/vulnix-scan.log";

  # vulnix 1.12.5 は __structuredAttrs を使う derivation (libssh2 など) の
  # patches を __json から読まないため, CVE 名のパッチが当たっていても
  # 未修正として報告する。上流が直せば --replace-fail がビルドを止める。
  vulnix = pkgs.vulnix.overrideAttrs (old: {
    postPatch = (old.postPatch or "") + ''
      substituteInPlace src/vulnix/derivation.py --replace-fail \
        'self.patches = patches or envVars.get("patches", "")' \
        'self.patches = patches or envVars.get("patches") or (" ".join(destructure(envVars).get("patches", [])) if "__json" in envVars else "")'
    '';
  });

  vulnix-scan = pkgs.writeShellApplication {
    name = "vulnix-scan";
    runtimeInputs = [ vulnix pkgs.python3 ];
    text = ''
      exec python3 ${../../../scripts/vulnix-scan.py} \
        --whitelist ${./vulnix-whitelist.toml} \
        --state-dir "${config.xdg.stateHome}/vulnix-scan" \
        "$@"
    '';
  };
in
{
  home.packages = [ vulnix-scan ];

  # 適用中の世代 (/run/current-system) を毎日走査し, 前回にない advisory だけを
  # macOS の通知で知らせる。スリープ中に予定時刻を過ぎた場合は復帰後に実行される。
  launchd.agents.vulnix-scan = {
    enable = true;
    config = {
      ProgramArguments = [ "${vulnix-scan}/bin/vulnix-scan" ];
      StartCalendarInterval = [{ Hour = 10; Minute = 0; }];
      EnvironmentVariables = {
        # vulnix が呼ぶ nix-store / nix は, ホストの nix-daemon と揃えるため
        # nixpkgs のものではなくシステムに入っているものを使う。
        PATH = "/nix/var/nix/profiles/default/bin:/run/current-system/sw/bin:/usr/bin:/bin";
        LANG = "C.UTF-8";
      };
      ProcessType = "Background";
      LowPriorityIO = true;
      StandardOutPath = logFile;
      StandardErrorPath = logFile;
    };
  };
}
