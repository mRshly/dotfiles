**推奨は、通常更新では「7日経過した候補」を選んでから PR を作り、緊急時は現在の nixpkgs に上流の最小パッチを当てる方式です。** これなら、パッケージの修正を取り込むために nixpkgs 全体のクールダウンを解除する必要がありません。nix-darwin・Home Manager 自体の修正に限り、対象 input と更新先 SHA を指定した例外を用意します。

Claude の分析で最も重要な訂正は、**「最悪約14日」という上限は現状の CI にはない**ことです。一方、「最新を取ると7日未満になりやすい」という懸念は、このリポジトリの更新履歴からも裏付けられます。

## 1. 現状と遅延の検証

| 調査項目 | 確認結果 |
|---|---|
| 更新対象 | `nixpkgs-unstable`、`nix-darwin`、`home-manager` の3 input。後ろ2つはルートの `nixpkgs` を `follows` し、両方の Mac で `home-manager.useGlobalPkgs = true`。現行の lock もこの構造と一致します。[flake.nix](/Users/shadowcomet/.local/share/chezmoi/flake.nix)・[flake.lock](/Users/shadowcomet/.local/share/chezmoi/flake.lock) |
| Renovate の動作 | 月曜 04:23 UTC に起動し、通常の input 個別更新を無効化して `lockFileMaintenance` を使います。固定版 `44.261.3` は候補生成時に、input 指定も年齢指定も付けず `nix flake update` を実行します。リポジトリの `.#update` は呼びません。[設定](/Users/shadowcomet/.local/share/chezmoi/.github/renovate.json)・[workflow](/Users/shadowcomet/.local/share/chezmoi/.github/workflows/renovate.yml)・[固定版の実装](https://github.com/renovatebot/renovate/blob/44.261.3/lib/modules/manager/nix/artifacts.ts) |
| CI の判定 | base を checkout し、base 側の `.#check-update` で両 SHA の lock を読みます。追加・変更された非 root ノードの `locked.lastModified` をすべて検査し、1件でも若ければ PR 全体が失敗します。変更のないノードと削除は対象外で、ちょうど7日で通過します。[workflow](/Users/shadowcomet/.local/share/chezmoi/.github/workflows/flake-lock-cooldown.yml)・[スクリプト](/Users/shadowcomet/.local/share/chezmoi/scripts/flake-update.py)・[テスト](/Users/shadowcomet/.local/share/chezmoi/tests/test_flake_update.py) |
| 再実行 | cooldown workflow のトリガーは PR の `opened`、`reopened`、`synchronize`、`ready_for_review`。期限到来時のタイマーはありません。README の運用は、表示された期限後に**同じ PR コミットの失敗ジョブを手動再実行**するものです。[workflow](/Users/shadowcomet/.local/share/chezmoi/.github/workflows/flake-lock-cooldown.yml)・[README](/Users/shadowcomet/.local/share/chezmoi/README.md) |

**実測。** ローカル Git 履歴で直近9件の `flake.lock` 更新について、コミットの committer 時刻から、その lock の `nixpkgs.locked.lastModified` を引くと **0.52〜3.97日で、9件すべて7日未満**でした。直近の Renovate PR #23 は **1.46日**です。ただし #23 のマージは12月2日 21:59 JST、cooldown 導入は同日 22:37 JST です。これは選ばれた rev の若さの実測であり、導入後の CI 失敗率や待ち時間の実測ではありません。[#23 のコミット](https://github.com/mRshly/dotfiles/commit/8393c3a)・[cooldown 導入コミット](https://github.com/mRshly/dotfiles/commit/2d00533)

**時間の読み方。** 固定した候補が通過できる最初の時刻は、変更された全ノードについての `max(lastModified) + 7日` です。たとえば月曜に nixpkgs がすでに3日前の rev でも、同じ PR の Home Manager が当日なら、待ちは約7日です。その後に誰も再実行しなければ失敗表示は残ります。次の月曜の Renovate 起動は同じ SHA の再検査を保証せず、候補が作り直されてより新しい rev が入れば期限も変わります。したがって「週次検出まで最大約7日＋固定候補を最大約7日寝かせる」は条件付きの目安です。上流での修正、チャンネル到達、手動再実行、マージ、両機の `switch` までの上限には使えません。[Nix の `lastModified` の定義](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-flake.html)・[Renovate の Nix manager](https://docs.renovatebot.com/modules/manager/nix/)

## 2. 通常更新は、公開済みのチャンネル履歴から選ぶ

**週1回の PR は維持できます。** `nixpkgs` では、実際に `nixpkgs-unstable` が配信した rev のうち、公開から7日を経過した最新のものを選びます。現行契約である `lastModified` の7日も検査します。Git の commit 時刻と、Hydra の検査を経てユーザーに配信された時刻は別です。`GET /commits?sha=nixpkgs-unstable&until=…` だけでは、そのブランチの祖先にあるものの、一度もチャンネル先端として配信されなかったコミットも候補になります。[Nixpkgs のチャンネル説明](https://nixos.org/manual/nixpkgs/unstable/#chap-channels)・[実際に配信した rev を扱う `npc`](https://github.com/samestep/npc)

実装の参照先は2つあります。

- **nixpkgs 用には `samestep/npc`** がこのリポジトリと同じ `nixpkgs-unstable` の履歴を扱い、Nix の releases S3 と Git 履歴を使って、実際にチャンネルが指した rev を特定しています。公式配信履歴から候補を引く実装の参考になります。[npc README](https://github.com/samestep/npc)
- **nix-darwin・Home Manager 用には `yawkat/flake-cooldown`** の first-parent 上で cutoff 以前のコミットを選ぶ方式が使えます。注意点として、同ツールのチャンネル専用処理が受理するのは `nixos-unstable` や `nixos-YY.MM` 系です。本件の `nixpkgs-unstable` は正規表現の対象外で、Action をそのまま導入すると失敗します。また、first-parent の commit 時刻を使う後ろ2 input では、現行と同じく「7日前から公開されていた」ことまでは証明しません。[flake-cooldown の実装](https://github.com/yawkat/flake-cooldown/blob/master/cooldown_update.py)

候補を選んだら、Nix で各 SHA の lock 情報を生成し、元の `original`、root input の対応、`follows` を保持したことを確かめます。すでに緊急対応で先行している input は巻き戻さず、他の input だけ進めます。履歴取得に失敗したときは、その旨を報告して既存 pin を維持します。現在の Renovate Nix manager は年齢条件を Nix に渡していないため、`minimumReleaseAge` の追加や日次起動だけではこの選択を実現できません。このリポジトリでは、既存の Python をローカルと週次 CI の共通の候補生成器にする方が、custom manager と lock 生成処理を別々に持つより単純です。[Renovate 固定版の実装](https://github.com/renovatebot/renovate/blob/44.261.3/lib/modules/manager/nix/artifacts.ts)・[minimumReleaseAge の適用範囲](https://docs.renovatebot.com/key-concepts/minimum-release-age/)

## 3. 緊急修正は現在のパッケージ集合に当てる

| 状況 | 推奨する対応 |
|---|---|
| 上流にレビュー可能な単独パッチがある | **第一選択。** 現在の `pkgs` で対象パッケージを `overrideAttrs` し、既存の `patches` に上流パッチを追加。パッチをリポジトリに収録するか、上流の commit と `fetchpatch` の hash を固定します。`flake.lock` の変更も年齢例外も不要です。[Nixpkgs の `overrideAttrs`](https://nixos.org/manual/nixpkgs/unstable/#sec-pkg-overrideAttrs) |
| 修正がセキュリティリリースとしてのみ提供される | 現行レシピに適用できるなら、そのパッケージの `version`、`src`、必要な vendor hash などに差分を限定します。複雑な移植が必要で、対象が独立した CLI なら、Claude 案 A の別 nixpkgs からの取り込みを次候補にします。[Nixpkgs のパッケージ保守指針](https://github.com/NixOS/nixpkgs/blob/master/pkgs/README.md) |
| nix-darwin・Home Manager 自体に修正がある | パッケージ overlay ではモジュール実装は変わらないため、該当 input だけを修正を含む既知 SHA に進めます。例外は `input・旧rev・新rev・対象PRのhead SHA・advisory` に結び付け、他の input には通常判定を適用します。[このリポジトリのモジュール構成](/Users/shadowcomet/.local/share/chezmoi/flake.nix) |
| 広く使われるライブラリで、ローカル再ビルドでは対応が間に合わない | 両ホストで必要な再ビルドとキャッシュの有無を見積もります。修正済みの公式チャンネル rev があり、そちらが早ければ、nixpkgs 全体の差分を明示した一回限りの承認を最終手段にします。固定で1〜2日待つ案 C は、取り込む変更の範囲を狭めず、緊急時にも待ちを足します。 |

**案 A の弱点は、対象パッケージ名を1個に絞っても、追加するコードを1個に絞れないことです。** `securityPkgs.foo` は別の nixpkgs で評価された derivation で、その世代のランタイムやライブラリを参照します。`follows` は flake input の共有を表すので、別の package set の依存を既存世代に付け替える効果はありません。独立した実行ファイルは併存しやすい一方、プラグインを同一プロセスにロードするものや言語拡張では ABI の整合も必要です。共有ライブラリでは、新版を追加しても別経路から脆弱な旧版が残り得ます。「差し替えリストが空でない」の検査だけでは足りません。[Nix の `follows`](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-flake.html)・[Nixpkgs の overlays](https://nixos.org/manual/nixpkgs/unstable/#chap-overlays)

**最小パッチにもコストがあります。** 現行 `pkgs` への overlay なら共通の `nixpkgs.overlays` を通じて両ホストと Home Manager に反映できますが、修正対象を参照する derivation は変わり、公式キャッシュにない再ビルドが発生し得ます。緊急 PR では両方の `darwinConfigurations.<host>.system` を `aarch64-darwin` でビルドし、`nix store diff-closures` で増減を、`nix why-depends` で問題の旧 store path への参照を確認します。同じバージョン表記へのバックポートや静的リンクではパッケージ名・版だけで判定できないため、対象 derivation のパッチと上流の回帰テストも確認します。完了条件は、両機で `switch` し、影響する常駐プロセスを再起動して修正版が使われたところです。[既存のビルド・適用手順](/Users/shadowcomet/.local/share/chezmoi/README.md)・[Nix の `why-depends`](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-why-depends.html)

## 4. 検知と上流遅延

**検知は週次更新から独立させて日次で回す**のが妥当です。Renovate の `vulnerabilityAlerts` は GitHub の Dependabot alerts を利用します。GitHub が追加した Nix 対応は flake input の *version updates* で、nixpkgs から評価した各 Mac のパッケージ閉包に対する *security updates* は対象外です。設定を `true` にするだけでは、この用途を満たしません。[Renovate の仕様](https://docs.renovatebot.com/configuration-options/#vulnerabilityalerts)・[GitHub の Nix 対応発表](https://github.blog/changelog/2026-04-07-dependabot-version-updates-now-support-the-nix-ecosystem/)

| 情報源 | このリポジトリでの使い方と限界 |
|---|---|
| `vulnix` | 両ホストのビルド結果を `vulnix --json <systemのstore path>` で走査し、新規所見を通知します。現在の Ubuntu の cooldown ジョブは Darwin システムをビルドしていないため、Apple Silicon のジョブか、各 Mac の適用済み世代で実行します。NVD と derivation の名前・版の照合はヒューリスティックで、バックポートや名前の違いによる誤検知・見逃しがあります。初期運用は通知に使い、DB 更新失敗と「所見ゼロ」を区別します。[vulnix の照合方式・JSON 出力](https://github.com/nix-community/vulnix) |
| Nixpkgs security tracker | Nixpkgs の属性と CVE を対応付ける情報源です。tracker が起票した nixpkgs issue や重要パッケージの勧告を日次で照合し、上流修正の有無を追います。対象機の閉包、Darwin での影響、バックポート済みかどうかは個別に確認します。[公式 tracker](https://tracker.security.nixos.org/)・[プロジェクトの説明](https://github.com/NixOS/nix-security-tracker) |
| OSV | 同定できた上流コンポーネントのバージョンや commit の補助照合に使えます。調査時点の公式データソース一覧には Nixpkgs が見当たらず、tracker 側でも Nixpkgs の OSV 形式データベースは未完の課題です。`flake.lock` の nixpkgs SHA 一つから、全パッケージの修正状況を判定する前提は置けません。[OSV のデータソース](https://google.github.io/osv.dev/data/)・[tracker issue #978](https://github.com/NixOS/nix-security-tracker/issues/978) |

**上流遅延には実例があります。** Nixpkgs の方針では、大量再ビルドを伴う通常変更は `staging → staging-next → master` と進み、チャンネルは所定の Hydra 検査後に更新されます。critical な修正は、大量再ビルドを伴わなければ `master`、伴えば `staging-next` が原則です。2026年の Unbound 1.25.1 では5月21日に更新 PR が開き、6月9日時点で、上流リリースから約20日後も `nixos-unstable` と `nixos-26.05` に未配信だったとの報告があります。これは本件の **`nixpkgs-unstable` の到達日を測った値ではありません**。ただし、修正 PR がすでにあってもチャンネル待ちがローカルの7日を上回り得ること、実際に組織内で CVE パッチを先に積み、チャンネル追従後に外す運用が報告されていることは確認できます。[Nixpkgs のブランチ方針](https://github.com/NixOS/nixpkgs/blob/master/CONTRIBUTING.md#staging)・[Unbound 更新 PR](https://github.com/NixOS/nixpkgs/pull/522508)・[当時の報告と保守者の説明](https://discourse.nixos.org/t/security-fixes-should-bypass-staging-unbound-cve-batch-as-a-case-study/78147)

**Claude が挙げた公開例もおおむね正確です。** `kazukit-dev/dotfiles#509` の約8日の巻き戻りは、その移行で11月21日の rev から13日の rev に移った個別実績です。`yawkat/javap#31` は唯一の input を常時免除しており、対象チャンネルも `nixos-unstable` です。Determinate の「10件中8件」は著名な攻撃例を調べた別分析の引用で、Nixpkgs における防御率の実測ではありません。`nixpkgs-weekly` 単独には、対象パッケージの修正だけを先に届ける機能は示されていません。[kazukit-dev #509](https://github.com/kazukit-dev/dotfiles/pull/509)・[yawkat #31](https://github.com/yawkat/javap/pull/31)・[Determinate の発表](https://determinate.systems/blog/nixpkgs-cooldown/)

## 5. 実装する場合の変更箇所と契約

| 変更箇所 | 保つべき契約 |
|---|---|
| `scripts/flake-update.py`、`tests/test_flake_update.py` | 候補選択と合否判定を分け、UTC の同一基準時刻を使う。通常は7日境界、公式チャンネル配信実績、期待する owner/repo/ref、旧 rev からの前進、`original` と `follows` の保持を検査。履歴が欠落した場合、将来時刻、緊急更新直後の巻き戻しもテストする。既存の原子的な lock 置換を保つ。 |
| `.github/workflows/renovate.yml`、`.github/renovate.json` | 通常の lock PR を生成する主体を一つにする。週次ジョブが共通の候補生成器を呼び、既存 GitHub App で PR を作る形なら、Nix の Renovate maintenance を重ねて動かさない。手動マージは維持する。 |
| `.github/workflows/flake-lock-cooldown.yml` | base 側の判定コードを使う現設計を保つ。現状は PR 内の `lastModified` をそのまま信頼するため、変更 rev の日時と取得元を信頼できる上流情報から照合する。緊急 input 更新の承認は現 head SHA と対象 rev に限定し、push 後は再承認。他の変更ノードは通常判定。PR ラベルや自由記述の `--reason` だけでは免除しない。必須チェック指定の有無は GitHub 側で確認する。 |
| `nix/darwin/common.nix`、小さな `nix/overlays/`、Darwin 検証ジョブ | 一時パッチごとに対象属性、上流 advisory・修正 commit、適用対象版、外す条件を記録する。適用対象版を過ぎたら再評価を求める。パッチだけの PR は `flake.lock` が変わらず現行 cooldown ジョブの検査が省略されるため、**Darwin ビルドと回帰確認は lock 差分の有無にかかわらず実行する**。 |
| 日次の検知ジョブ、`README.md` | ホスト・評価した rev または適用済み世代・所見・データ更新時刻を記録する。README に、該当性判断、緊急パッチ、両機への適用、通常 pin が追いついた後のパッチ除去までを書く。 |

導入順は **① 最小パッチの手順と日次検知、② 通常更新の候補選択、③ モジュール用の SHA 限定例外** を勧めます。①だけで、現行の7日チェックを弱めずに、次のパッケージ脆弱性へ対応できます。残る主なリスクは、勧告の取りこぼし、バックポートの適用ミス、共有ライブラリの再ビルド時間、マージから両機への適用までの時間です。今回の確認範囲はリポジトリ、ローカル Git 履歴、公開資料で、GitHub 側の保護設定、Darwin 上でのスキャナー実行、両機の適用済み世代は未検証です。