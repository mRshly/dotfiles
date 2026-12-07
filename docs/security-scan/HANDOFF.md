# 引き継ぎ: 脆弱性スキャンと緊急パッチ (feat/vulnix-security-scan)

2026-12-07 時点。別の Mac で作業を再開するためのメモ。作業が main に入ったらこのディレクトリは削除してよい。

## 経緯

- 発端: CI の flake.lock クールダウン (7 日) を保ったまま, セキュリティ修正だけは最速で当てたい。
- Codex (gpt-6.2-astra) のレビュー結果: [codex-cooldown-review.md](codex-cooldown-review.md)
  - 「最悪約 14 日」という上限は現状の CI には無い (期限後の再実行が手動のため)。
  - 推奨の導入順: ① 最小パッチの手順と日次検知, ② 通常更新で 7 日経過した channel rev を選ぶ, ③ nix-darwin / Home Manager 用の SHA 限定例外。
- このブランチは ① だけを実装している。
- スキャン方式の追加調査 (Readwise の記事 5 本との比較を含む): [codex-scan-research.md](codex-scan-research.md)
- 推奨構成の図解 (非公開のアーティファクト): https://claude.ai/artifact/CLpZUwvdgHHmEeeihJ4Qqr

## ブランチの状態

- origin/main `5b68a1c` から分岐。PR は未作成。主なコミットは `3df946f` (vulnix の日次スキャンと緊急パッチ) と `0b65f33` (台帳を 1 項目 1 ファイルにし, `prune-security-patches` を追加)。
- 方針として決めたこと:
  - CI (GitHub Actions の Linux など) では検証しない。launchd だけで動かす。
  - 下の「未着手」の項目は, 指示があるまで進めない。

| ファイル | 役割 |
|---|---|
| `nix/home/services/vulnix-scan.nix` | vulnix に postPatch を当てたうえで, `vulnix-scan` コマンドと launchd エージェント (毎日 10:00) を定義する。 |
| `scripts/vulnix-scan.py` / `tests/test_vulnix_scan.py` | 実行時閉包を `--closure` でスキャンし, 前回に無かった advisory だけを macOS に通知する。失敗も通知する。テストは 9 件。 |
| `nix/home/services/vulnix-whitelist.toml` | 初回の 32 件を分類した結果。各項目に理由と `until` がある。 |
| `nix/security-patches/` / `nix/overlays/security-patches.nix` | 緊急パッチの台帳と overlay。項目は `entries/<attr>.nix` に 1 つずつ置く。`default.nix` が契約 (欠けた項目, `fixedIn` は数字だけの版のリスト, advisories は CVE ID だけ, パッチ名から抜き出した CVE ID と完全一致, `version` が修正済みでない) を検査し, 状態 (active / fixed / moved / missing) を決める。fixed になるのは, nixpkgs の版が数字と . だけで, `fixedIn` のどれかと最後の要素以外がすべて一致し (同じリリース系列), その版以上のときだけ。overlay は active 以外で throw する。 |
| `scripts/security-patches-prune.py` / `tests/test_security_patches_prune.py` | `nix run .#prune-security-patches`。flake が overlay を当てない nixpkgs で作った状態の JSON を読み, fixed の項目のファイルを 1 コミットで消す。評価した木が HEAD でない, または評価した nixpkgs の narHash が `HEAD:flake.lock` と違えば拒否する。コミットは一時 index と `commit-tree` で作り, `update-ref` で旧値を確かめてからブランチを進める (pre-commit フックは動かない)。作業ツリーの更新に失敗したらブランチを戻す。moved と missing は報告して終了コード 1。 |
| `flake.nix` | `checks.aarch64-darwin.security-patches` (パッチを当てたパッケージのビルド) と `security-patches-ledger` (台帳の判定の単体テスト, フィクスチャは `nix/checks/fixtures/`) を追加した。 |
| `nix/darwin/common.nix`, `nix/home/default.nix`, `README.md` | overlay と module を読み込み, 運用手順を書いた。 |

## 実装上の注意

- vulnix 1.12.5 は, 脆弱性を見つけたときもエラーのときも終了コード 2 を返す。そのため成否は JSON を読めたかどうかで判定している。
- vulnix は `__structuredAttrs` を使う derivation の `patches` を読まない。これを postPatch で直している (libssh2 の誤検知 10 件の原因)。上流の vulnix を更新したら, `--replace-fail` が失敗しないか確認すること。
- vulnix は CVE ID を名前に含むパッチを修正済みとみなす。緊急パッチの名前に CVE ID を必ず入れるのはこのため。
- 初回の 32 件の内訳: 名前の衝突 16 件 (Jenkins の Git プラグイン, MediaWiki の Cargo など), structuredAttrs の不具合 10 件, 修正済みの版 5 件, sqlite `.recover` 1 件 (リスクは低いと判断)。
- whitelist の期限: sqlite は 2027-01-31, 修正済みの版は 2027-03-31, 名前の衝突は 2027-06-30。

## 再開時にやること

```sh
git fetch origin
git switch feat/vulnix-security-scan
nix flake check
uv run --no-project python -m unittest tests/test_vulnix_scan.py tests/test_flake_update.py tests/test_security_patches_prune.py
sudo darwin-rebuild switch --flake ".#$(scutil --get LocalHostName)"
vulnix-scan   # 期待値: "No new advisories (0 known)."
```

- **確認済み (ShadowMercury, 2026-12-07)**: `switch` の後, NVD のデータを取得したうえで `vulnix-scan` が "No new advisories (0 known)." を返した。launchd への登録 (`org.nix-community.home.vulnix-scan`, 毎日 10:00) も確かめた。`switch` で増えたのは vulnix 関連の追加だけだった。
- **確認済み (ShadowComet, 2026-12-07)**: `vulnix-scan` が "No new advisories (0 known)." を返した。launchd への登録 (`org.nix-community.home.vulnix-scan`) も確かめた。
- 今後 0 件でなくなったら, 残った項目を上の分類に沿って仕分ける。
- 適用後, launchd に登録されたことを `launchctl list | rg vulnix` で確認する。ログは `~/Library/Logs/vulnix-scan.log` にある。

## 未着手 (ユーザーの指示待ち)

### pnpm 12.9.0 の見逃し

- GHSA-jg5c-8mvg-5wph / CVE-2026-145650 (CVSS 10.0, path traversal)。影響範囲は pnpm >=12.0.0 <12.10.0 で, `enable-global-virtual-store=true` のときに限る。
- vulnix で検出できなかった理由: NVD が "Received" のままで CPE が無い。OSV と GitHub のグローバル DB も 2026-12-07 時点で未収録だった。pnpm リポジトリの advisories API と CVE の CNA レコード (`pkg:npm/pnpm`) にだけ載っていた。
- ShadowComet では 2026-12-07 時点で「悪用できる条件にない」と判断した。global virtual store が未設定で, `~/Library/pnpm` も無く, `~/ghq` 配下のプロジェクトにも有効化しているものは無かった。
- ShadowMercury では条件が違った。設定は未定義 (`pnpm config get enable-global-virtual-store` が `undefined`) だが, `~/Library/pnpm/store/v11/links/` に 76 件があり, 最後の書き込みは 2026-10-27。同じ store の `projects/` には `pnpm dlx` のキャッシュ 3 件と `~/developer/nw2026` などのプロジェクト 4 件が登録されていた。当時の pnpm の版と, pnpm 12 での既定値は確かめていない。
- 両方の Mac で入っている pnpm は 12.9.0 で, 緊急パッチは当てていない (overlay を当てない nixpkgs と store パスが同じ)。
- nixpkgs master は 2026-12-07 時点でまだ 12.9.0 (Rust 版, generic-rust.nix)。
- 対応の選択肢:
  1. `enableGlobalVirtualStore: false` を明示する。**実施済み** (`nix/home/programs/package-managers.nix`)。生成した `config.yaml` を pnpm 12.9.0 が `false` と読むことを確かめた。両方の Mac で switch すると効く。nixpkgs の pnpm が 12.10.0 以上になったら外してよい。
  2. overlay で pnpm を 12.10.0 に上げる。
  3. OSV / GHSA で検知する。

### 検知の拡張 (Codex の推奨)

- vulnix は残す。
- 重要なツール (pnpm, uv, bun, node) について, 上流リポジトリの Security Advisories を照会する。
- `meta.identifiers.purl` で座標を確認できた部品だけを OSV querybatch に照会する。
- GHSA / CVE / OSV の別名をまとめる。取得の障害は取得先ごとに扱う。
- KEV と EPSS で優先度を付け, CVE の無い advisory は「不明」と表示する。
- Claude の評価: まず上流 advisory の監視リストだけを入れるのがよい。OSV, KEV / EPSS, SBOM 系 (sbomnix, bombon, grype, trivy) は後回しにする。

### Codex の導入順の ② と ③

- ② 通常更新で, 公開から 7 日経過した channel rev を選ぶ。
- ③ nix-darwin / Home Manager 用の SHA 限定例外。
- 詳細は [codex-cooldown-review.md](codex-cooldown-review.md) の 2 章と 5 章を参照。
