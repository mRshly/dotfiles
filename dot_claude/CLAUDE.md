# 開発スタイル

- 契約によるプログラミングを行う
- 関心の分離を意識する
- コメントが不要となるようなコーディングを行う

# ツール

- 内容検索: `grep` ではなく `rg` (ripgrep) を使う
- ファイル検索: `find` ではなく `fd` を使う
- Git のステージング: パスを明示する (`git add <path>...`). `git add -A` や
  `git add .` は使わない (理由: どちらも settings で拒否されているため,
  これらを含む commit コマンドは無人実行を止めてしまう)
- `git add -p` を使わない部分ステージング: ステージしたい内容そのものを
  index に書き込み (`git hash-object -w <file>` の後に
  `git update-index --cacheinfo 100644,<blob>,<path>`), その後
  `git diff --cached` と `git diff` の両方を確認する (理由: `-U0` のパッチを
  `git apply --cached --unidiff-zero` で適用したところ, hunk が誤った位置に
  入った)
- worktree で隔離されたセッション: 複数ステップのシェル作業は, パスを引数で
  受け取るスクリプトファイルとして実行する (理由: 複合コマンド, `cd`,
  メインのチェックアウトに対する `git -C` は, worktree 内に留まることを
  ハーネスが検証できない場合に拒否される)
