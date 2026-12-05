{ lib, pkgs, ... }:

{
  programs.git = {
    enable = true;
    # settings は旧 extraConfig (pinned home-manager でリネーム済み)。
    # 生成先は ~/.config/git/config。~/.gitconfig に同じキーが残っていると
    # そちらが優先されるため、重複キーの掃除は first-switch-checklist を参照。
    settings = {
      core.editor = "nvim";
      merge.tool = "nvimdiff";
      mergetool = {
        prompt = false;
        keepBackup = false;
        nvimdiff.layout = "LOCAL,BASE,REMOTE /MERGED";
      };
      diff.tool = "difftastic";
      difftool = {
        prompt = false;
        difftastic.cmd = ''${lib.getExe pkgs.difftastic} "$LOCAL" "$REMOTE"'';
      };
      pager.difftool = true;
      alias = {
        dft = "-c diff.external=difft diff";
        dl = "-c diff.external=difft log -p --ext-diff";
        ds = "-c diff.external=difft show --ext-diff";
      };
    };
  };

  programs.delta = {
    enable = true;
    enableGitIntegration = true;
    options = {
      navigate = true;
      line-numbers = true;
    };
  };

  programs.difftastic.enable = true;
}
