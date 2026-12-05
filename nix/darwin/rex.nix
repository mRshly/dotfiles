{ ... }:

{
  # Rex の GUI 設定（Settings で変える見た目の項目）。キー設定は
  # ~/.config/rex/init.lua 側で管理している。
  # カスタムテーマ（Workspace.customThemes / Workspace.darkThemeID）は
  # 取り込むたびに ID が変わるため宣言しない。新しい Mac では
  # Settings > Theme > Import でテーマファイルを読み込み、手で選ぶ。
  system.defaults.CustomUserPreferences."com.superlogical.rex" = {
    "Workspace.interfaceStyle" = "blendTheme";
    "Workspace.lightThemeID" = "merino-light";
    "Workspace.paneDensity" = "compact";
    "Workspace.sidebarPosition" = "right";
    "Workspace.tabBarEdge" = "top";
    "Workspace.prefersSampledPaneRim" = true;
    "Workspace.tabIconTintMode" = "off";
  };
}
