# Nix で管理する Mac 2 台の脆弱性スキャン

2026-12-07 調査。**毎朝の vulnix を残し、導入済みの言語パッケージを OSV に照会する。pnpm など優先度の高いツールについては上流リポジトリの公開 Security Advisories も直接読む。** 今回の pnpm 12.9.0 は、正しい npm パッケージ名で照会しても OSV と GitHub のグローバル API では検出できず、上流リポジトリの一覧では検出できた。2 台で最初に追加する価値があるのはこの取得経路である。

## pnpm で何を検証できたか

| 2026-12-07 に確認した対象 | 観測結果 |
|---|---|
| 適用中の実行時閉包 | 手元の Mac で `nix-store -qR /run/current-system` に pnpm 12.9.0 の本体と fish 補完が存在した。flake 上では ShadowComet と ShadowMercury はともに aarch64-darwin。もう一台の適用世代は未確認。 |
| pnpm の公開勧告 | 一覧 API から GHSA-jg5c-8mvg-5wph を取得。個別 API の公開日時は 11 月 20 日 16:57 UTC、CVSS は 10.0、パッケージは npm の pnpm、範囲は 12.0.0 以上 12.10.0 未満。修正版は 12.10.0。本文の実機確認は 12.4.1 までで、影響には global virtual store の有効化と依存解決を伴うインストールが関わる。12.9.0 は構造化範囲に含まれる。10 月 6 日の 12.10.0 リリースノートでも該当修正を確認できる。[上流の一覧 API](https://api.github.com/repos/pnpm/pnpm/security-advisories)・[上流の勧告](https://github.com/pnpm/pnpm/security/advisories/GHSA-jg5c-8mvg-5wph)・[修正版リリース](https://pnpm.io/blog/releases/12.10.0) |
| GitHub Advisory Database | グローバル API の個別 GHSA は HTTP 404。既定の reviewed 一覧を npm の pnpm@12.9.0 で絞っても対象 ID は返らなかった。同じ GHSA ID をリポジトリの API で取得すると公開状態で、CVE 欄は null だった。両 API の収録・更新を同時とは扱えない。[グローバル API](https://api.github.com/advisories/GHSA-jg5c-8mvg-5wph)・[一覧の検索条件](https://docs.github.com/en/rest/security-advisories/global-advisories#list-global-security-advisories)・[リポジトリの個別 API](https://api.github.com/repos/pnpm/pnpm/security-advisories/GHSA-jg5c-8mvg-5wph) |
| OSV | 公開 querybatch に npm/pnpm と版 12.9.0 を渡すと 0 件。版付き purl でも 0 件。同じバッチの陽性対照 lodash@4.17.15 では 5 件を取得した。これは照会時の結果であり、11 月の OSV の履歴や未収録の理由までは示さない。[OSV API](https://google.github.io/osv.dev/api/) |
| CVE と NVD | CNA の公開は 12 月 6 日 00:16 UTC。CVE レコードに `pkg:npm/pnpm`、SemVer の影響範囲、上流 GHSA への参照がある。NVD の公開は同日 01:18 UTC。状態は Received で configurations は存在しなかった。CVE 発行後なら、CNA データからも CPE を待たずに突合できる。[CVE JSON](https://cveawg.mitre.org/api/cve/CVE-2026-145650)・[NVD API](https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2026-145650) |

**見逃しの説明。** vulnix 1.12.5 は NVD のノードの product を索引に入れ、pname と version で検索する。確認した NVD レコードには索引に入る適用条件がないため、この入力からは pnpm を検出できない。初回スキャン時のローカルキャッシュまでは再現していない。NIST は 2026 年 4 月から全件を直ちに詳細化する運用を改め、KEV・連邦政府利用・重要ソフトウェアを優先している。この CVE に将来 CPE が付くかは未確定。[vulnix 1.12.5 の索引](https://github.com/nix-community/vulnix/blob/1.12.5/src/vulnix/nvd.py)・[NIST の方針](https://www.nist.gov/news-events/news/2026/04/nist-updates-nvd-operations-address-record-cve-growth)

## 方式の比較

速度欄は照会できるようになる条件を表す。日次起動では各情報源への反映後、次に Mac がスキャンを完了した時点で通知できる。以下の誤検知の評価は仕組みに基づく。依頼文にある初回 32 件の集計を再測定したものではない。

| 方式 | GHSA 公開からの速度・照合の精度 | 2 台の Darwin での利用・保守状況 |
|---|---|---|
| vulnix | NVD の製品情報を待つ。言語レジストリに属さないネイティブ依存も対象。product 名だけでは Jenkins Git Plugin と Git 本体などを取り違える。Nix のバックポートを考慮できる点は残したい。 | 対象ブランチに launchd と structuredAttrs 対応がある。リリース 1.12.5 は 2026 年 7 月。ローカル修正は上流更新時に再確認。[リリース](https://github.com/nix-community/vulnix/releases/tag/1.12.5) |
| Nixpkgs security tracker | 公開 issue で Nix 側のパッケージ・対応状況を確認できる。候補とレビュー済み判定を区別する。GHSA 公開と同期する保証はなく、未掲載から安全とは判断できない。ブランチ・修正コミットと使用中の pin／overlay の照合が必要。 | HTTP で両 Mac から使える。公式 API に GET /api/v1/issues、/api/v1/issues/{code}、/api/v1/suggestions/by-cve/{cve_id} がある。公式 OSV 出力の要望 #978 は open。外部 PoC があり、修正された nixpkgs コミットの特定が課題。Vulnpatch による第三者の OSV 形式フィードもある。公式 OSV.dev の Nix 照会としては扱えない。[API](https://tracker.security.nixos.org/api/docs/)・[公式 issue](https://github.com/NixOS/nix-security-tracker/issues/978)・[PoC](https://github.com/LeSuisse/nixpkgs-security-advisory-osv)・[Vulnpatch の収録条件](https://docs.vulnpatch.dev/api/osv-nixpkgs) |
| OSV API / OSV-Scanner | GHSA、PyPA、RustSec などを各データ源の収録後に照合できる。正しい ecosystem・名前・版があれば同名異製品を減らせる。今回の GHSA は未検出。一般の Nix 閉包を名前だけで与えても上流パッケージと結び付かない。 | API を既存 Python から利用可能。CLI は Darwin 版あり、v2.7.1 は 11 月公開。CycloneDX JSON は `osv-scanner scan source -L sbom.cdx.json` で読める。対応する purl が入った明細の件数も確認する。[OSV データ源](https://osv.dev/list)・[SBOM 入力](https://google.github.io/osv-scanner/usage/scan-source)・[リリース](https://github.com/google/osv-scanner/releases/tag/v2.7.1) |
| GitHub のグローバル／リポジトリ API | グローバル一覧の ecosystem と affects で既収録の版を照会できる。上流の公開勧告一覧は、そのプロジェクトが GitHub に公開した時点から読める。モノレポは同じ repo に複数製品があるので、勧告中の package と版も照合する。範囲が曖昧なら要確認とする。 | ともに公式 REST API で Darwin 非依存。上流一覧は少数の重要ツールに絞れば、レート制限と repo 移転の追従コストを抑えられる。[上流 API](https://docs.github.com/en/rest/security-advisories/repository-advisories#list-repository-security-advisories)・[グローバル API](https://docs.github.com/en/rest/security-advisories/global-advisories) |
| sbomnix → CycloneDX | 実行時閉包が既定。SBOM の生成だけでは勧告は増えない。正確な CPE を優先し、推測 CPE を無効化できる。store path 単独では nixpkgs のメタデータ補完を省略する。main の明示 purl 読み取りには導出 JSON 側の対応も必要。付属 vulnxscan の OSV クライアントは公式説明上 ecosystem を省いて照会するため、この用途では誤検知が増える。 | flake に aarch64-darwin がある。v1.10.0 は 11 月公開。main の機能を pin 済みの版で使えるかは別途確認が必要。世代変更時の棚卸しに向く。[生成と制約](https://github.com/tiiuae/sbomnix)・[vulnxscan](https://github.com/tiiuae/sbomnix/blob/main/doc/vulnxscan.md)・[flake](https://github.com/tiiuae/sbomnix/blob/main/flake.nix) |
| bombon → CycloneDX | flake の対象 derivation に buildBom を適用。Rust・npm・pnpm・Go 等で vendored SBOM を明示的に加えられ、閉包に単独で現れない部品を調べられる。ビルド専用依存、機能フラグ、同梱物の実行可能性による過大評価は残る。 | flake は Intel/Apple Silicon Darwin を列挙。最新タグは 0.4.0（2025 年 10 月）、リポジトリ更新は 2026 年 12 月。main の helper は採用コミットを固定する。2 台すべてのパッケージの生成を毎朝行うより、重要な個別パッケージに適する。[vendored SBOM](https://github.com/nikstur/bombon#vendored-dependencies)・[flake](https://github.com/nikstur/bombon/blob/main/flake.nix)・[リリース](https://github.com/nikstur/bombon/releases) |
| CycloneDX → Grype | `grype sbom:sbom.cdx.json`。言語パッケージは対応 DB 反映後に検出可能。CPE による候補も得られるため、根拠を分けて読む。入力の purl や CPE が誤っていれば同じ誤りを引き継ぐ。 | macOS 配布あり。v0.122.1 は 11 月公開。ローカル DB の更新時刻も記録する。棚卸し時の比較に適する。[入力](https://oss.anchore.com/docs/guides/vulnerability/scan-targets/)・[リリース](https://github.com/anchore/grype/releases/tag/v0.122.1) |
| CycloneDX → Trivy | `trivy sbom sbom.cdx.json`。対応する言語 DB の反映後に照合。公式が、他ツール製 SBOM では独自プロパティ不足により精度が落ち得ると明記。Nix 製 SBOM の 0 件を陰性の証明にできない。 | macOS 配布あり。v0.77.0 は 12 月公開。外部 SBOM を日次運用に採る前に既知の陽性例で比較する。[入力と制約](https://trivy.dev/docs/v0.60/guide/target/sbom/)・[リリース](https://github.com/aquasecurity/trivy/releases/tag/v0.77.0) |

## derivation から何を照会するか

手元の実行時閉包にある次の 3 例を版付き purl で OSV querybatch に渡した。いずれも今回の応答は 0 件。対応付けの根拠はパッケージごとに異なる。

| 閉包の出力 | 上流の照会キー | 対応付けの根拠と限界 |
|---|---|---|
| pnpm-12.9.0 | `pkg:npm/pnpm@12.9.0` | pnpm の勧告が npm/pnpm を、CNA が同じ purl を指定する。実装言語が Rust でも、本件の勧告で使われる座標は npm。fish 補完出力で二重に通知する必要はない。[CNA レコード](https://cveawg.mitre.org/api/cve/CVE-2026-145650) |
| python3.14-packaging-26.3 | `pkg:pypi/packaging@26.3` | 手元のインストール済み dist-info/METADATA から Name=packaging、Version=26.3 を確認した。Python 本体の版や import 名を配布名として送る誤りを避けられる。[PyPI 配布物](https://pypi.org/project/packaging/26.3/) |
| ripgrep-16.0.0 | `pkg:cargo/ripgrep@16.0.0` | CLI 名は rg、配布 crate 名は ripgrep。上流 crate と版を指定する。Cargo.lock の全 crate が対象バイナリにリンクされたという意味にはならない。[crate](https://crates.io/crates/ripgrep/16.0.0) |

実装では実行時閉包の output path と deriver を記録し、同じ世代を作った nixpkgs と overlay の評価結果に output path で結び付ける。優先順は、①上流製品と版に一致する `meta.identifiers.purl(s)`、②インストール済み配布メタデータ、③上流資料を添えた少数の手動対応表。purl が GitHub ソースやタグを指す場合、npm/PyPI への対応には独立した根拠が要る。生成された汎用 purl や pname だけで各レジストリを一斉検索すると、名前衝突を再導入する。対応付け不能、deriver の GC、版不明は記録に残す。sbomnix の main は singular の purl のみを読み、欠落時は生成値に戻る。[nixpkgs の識別子仕様](https://github.com/NixOS/nixpkgs/blob/master/doc/stdenv/meta.chapter.md#package-url-sec-meta-identifiers-purl)・[sbomnix の実装上の制約](https://github.com/tiiuae/sbomnix#purls-from-derivation-metadata)

OSV は `POST /v1/querybatch` に例えば `{"queries":[{"package":{"purl":"pkg:npm/pnpm@12.9.0"}}]}` を送り、応答の各 ID は `GET /v1/vulns/{id}` で詳細・aliases・撤回を確認する。GitHub 上流は `GET /repos/pnpm/pnpm/security-advisories` をページ送りし、npm の SemVer として範囲を判定する。他の言語の版には各エコシステムの規則を使う。構造化範囲と本文に差があれば両方を提示し、通知から落とさない。[OSV API](https://google.github.io/osv.dev/api/)・[GitHub リポジトリ勧告 API](https://docs.github.com/en/rest/security-advisories/repository-advisories)

## 2 台への導入順と照合基準

1. **既存の launchd と差分通知を使う。** 各ホストで /run/current-system を毎朝 10 時に解決し、vulnix と、まず pnpm の上流照会・確認済み座標の OSV 照会を行う。閉包の棚卸しは世代ごとに再利用し、勧告は同一世代でも毎日更新する。現行 scripts/vulnix-scan.py の pname と CVE の組を、製品座標・版・勧告の別名集合に拡張する。異なる出力は根拠として残し、同じ GHSA に後から CVE が付いても二重通知を避ける。CNA の参照 URL も別名の根拠になる。
2. **照合の確度を記録する。** ネイティブ製品は、由来を確認した CPE の part/vendor/product と版・対象 OS の条件で絞る。例として Jenkins の vendor/product と Git 本体の組を分ける。vendor の欠落・表記変更・複数候補は手動確認に残し、一律に除外しない。vulnix の JSON で vendor の根拠が得られない場合は該当 CVE の NVD configurations を確認する。既存 whitelist は理由と期限を活用し、他の情報源まで無条件で抑止しない。[NVD の CPE・適用条件](https://nvd.nist.gov/developers/vulnerabilities)・[vulnix](https://github.com/nix-community/vulnix)
3. **パッチと障害を製品別・取得先別に扱う。** OSV や上流は通常、同じ版に Nix が適用した修正を認識しない。security-patches.nix の advisory・版・パッチハッシュと、実際に導入した derivation の対応を確認して抑止する。structuredAttrs 対応は継続する。HTTP エラー、レート制限、解析失敗、ページ取得漏れでは当該情報源の前回成功結果を保持し、障害を通知する。他の取得先で新しく見つけたものは通知する。
4. **導入判定をローカルで行う。** 上流一覧から pnpm 12.9.0 を拾い、12.10.0 は同じ勧告の対象外、Git 本体に Jenkins の勧告を割り当てず、修正済み derivation は再通知しないことを固定した公開データで確認する。2 台それぞれで閉包の世代、対象数、照会可能・未分類の内訳、最終成功時刻を見る。二台目での実行、各 SBOM スキャナの実走・精度比較は今回の調査では行っていない。

残る範囲は、同梱・静的リンクされた依存、後からプロジェクトや npm が導入した依存、Homebrew・macOS 本体、上流が GitHub 外だけで出す告知である。必要になった順に、重要 CLI の vendored SBOM、プロジェクトの lockfile、上流の公式告知を足す。OSV 形式の公式 Nix データが利用可能になった際は、バックポート済みの既知例を正しく判定できるかで移行を決める。

## Readwise 記事との比較

| 記事 | 記事から得た観点と Web 調査との照合 | 推奨に反映する変更 |
|---|---|---|
| [NTT ドコモビジネスの分類漏れ事例](https://engineers.ntt.com/entry/202510-chisaka/entry/) | 同じ Trivy DB でも、Ubuntu のバイナリ名だけを使うとソース名 linux-gcp-5.15 の勧告が落ちた。Trivy の外部 SBOM に関する注意と整合する。Nix の output、derivation、配布パッケージの関係にも同種のずれがある。 | 棚卸しに出力名・上流名・取得根拠・版を残す。新世代で重要ツールの分類が消えた場合は、検出件数が 0 でも通知する。Ubuntu 用の名前照合規則をそのまま Darwin に移さない。 |
| [PKSHA の minimumReleaseAge と例外の再計算](https://zenn.dev/pksha/articles/audit-override-auto-sync) | 修正版が親の許容範囲内なら待機の例外、範囲外の推移依存には override も使い、不要になった例外を外す。これはプロジェクト依存を解決する際の話。Nix 管理の pnpm 本体には nixpkgs の更新・パッチ経路がある。 | 7 日待機は維持し、例外には対象版、根拠、解除条件を付ける。期限切れ・上流追従を毎回確認する。取得障害で空結果になった日は例外を自動削除しない。 |
| [＠IT の NIST 方針変更記事](https://atmarkit.itmedia.co.jp/ait/spv/2604/17/news034.html) | 書き出しは記事の導入までだが、NIST 原文で全件の即時詳細化をやめる方針を確認できた。pnpm は実際に NVD の CPE が欠ける一方、CNA は purl を提供していた。[NIST 原文](https://www.nist.gov/news-events/news/2026/04/nist-updates-nvd-operations-address-record-cve-growth) | CVE 番号が判明したら CNA の affected、packageURL、references も確認する。全 CVE のミラー運用はせず、上流勧告の補強と別名統合から使う。 |
| [arnica/depsguard](https://github.com/arnica/depsguard) | パッケージマネージャの実効設定のずれを点検できる。既存の nix/checks/package-manager-policy.nix は宣言値を検査するので目的が一部重なる。どちらも導入済み pnpm の脆弱版照合とは別の作業。 | 各 Mac の設定確認には必要時に読み取り専用の depsguard scan を使う。修正は Home Manager の宣言側で行う。毎日の閉包スキャナと設定書換ツールを増やさずに済む。 |
| [岡田良太郎「脆弱性とこれからの話」](https://speakerdeck.com/okdt/vulnerability_and_thefuture-2026shiojiri) | purl は配布座標、CPE は製品照合に向く。KEV は悪用の確認、EPSS は今後 30 日に悪用が観測される確率、CVSS は技術的深刻度。採番前の勧告や未採点の問題を CVSS だけで選別すると落ちる。[CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog)・[FIRST EPSS](https://www.first.org/epss/) | 照合した全件を保存し、端末での利用条件・KEV・EPSS・修正版の有無で対応順を変える。CVE がない GHSA も通知する。KEV 追加や新たな修正版公開は既知の勧告でも再通知する。 |

**更新後の推奨。** まず両 Mac の日次 launchd に「既存 vulnix ＋ 重要ツールの上流勧告 ＋ 座標を確認できた部品の OSV」を載せる。pnpm のように依存を取得・実行するツールは優先して監視する。各端末で KEV 該当、または上流が深刻とし利用条件が該当・未確認のものは当日の確認対象にする。残りは日次要約で追い、EPSS はその並べ替えに使う。未採番・スコア欠落は「不明」と表示する。世代を切り替えたら、重要部品の識別漏れと例外の解除条件を同時に点検する。

**今回の pnpm への適用。** 手元の端末では 12.9.0 が閉包にあるので、対象プロジェクトの global virtual store 設定と、導入した derivation に修正があるかを確認する。上流の 12.10.0 は調査時点で公開から 7 日を超えている。通常の待機条件を満たす nixpkgs コミットで修正版以上に更新できればそれを選ぶ。チャンネル追従待ちで緊急なら、上流の修正を検証し、現行の版限定・ハッシュ固定 overlay で適用可能か確認する。pnpm 本体を直すためにプロジェクトの minimumReleaseAge を緩める必要はない。各 Mac の適用世代で修正を確認して完了とする。[pnpm 12.10.0](https://pnpm.io/blog/releases/12.10.0)
