{ lib, ... }:

# fish の補完の入手元をここで一元的に宣言する。
#   nixpkgs のツール : パッケージ同梱の vendor_completions.d を Home Manager の
#                      プロファイル経由で fish が自動で読むので宣言は要らない。
#   brew のツール    : brew が配置する vendor_completions.d を
#                      fish_complete_path に加える。
#   補完を同梱しないツール : 生成コマンドを completions/<cmd>.fish に置き、
#                      fish がそのコマンドを初めて補完するときに実行する。
# config.fish で補完を source してはならない。Home Manager が config.fish の
# 末尾で fish_complete_path を設定し直すと、読み込み済みの補完は破棄されて
# 二度と読み直されない。
let
  brewCompletionsDir = "/opt/homebrew/share/fish/vendor_completions.d";

  # brew の cask で入れているが補完ファイルを同梱しないもの。
  generatedCompletions = {
    op = "op completion fish";
    zed = "zed --completions fish";
  };

  lazyCompletion = command: generator:
    lib.nameValuePair "fish/completions/${command}.fish" {
      text = ''
        if command -q ${command}
            ${generator} | source
        end
      '';
    };
in
{
  xdg.configFile = lib.mapAttrs' lazyCompletion generatedCompletions;

  # man ページから生成した補完 (generated_completions) より brew 同梱の補完を
  # 優先するため、その手前に挿入する。
  programs.fish.interactiveShellInit = ''
    begin
        set -l generated (string match -- '*/generated_completions' $fish_complete_path)
        set -l others (string match -v -- '*/generated_completions' $fish_complete_path)
        set fish_complete_path $others ${brewCompletionsDir} $generated
    end
  '';
}
