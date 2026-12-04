import type { EngineInterface, ModelCompleteResult, Register } from 'claude-code'

const SYSTEM = [
  'あなたはシェルコマンドの解説者です。',
  '与えられたコマンドが実際に何をするかを、承認前の人に向けて日本語で説明してください。',
  '出力は次の形式のプレーンテキストのみ。前置きや Markdown 記法は書かない。',
  '1 行目: 何をするかの要約。一目で分かる 40 字以内の 1 文。',
  '2 行目以降: 「・」で始まる箇条書きを最大 5 行。各部分の処理、書き込み・削除・ネットワーク送信などの副作用、注意点。',
  '副作用の無い読み取り専用のコマンドなら、そう明記する。',
  'sandbox の外で実行される旨が書かれていたら、sandbox 外で何に触れうるかも箇条書きに含める。',
].join('\n')

type Explanation = { summary: string; details: string[] }

// tool_use_id ごとに説明を覚え、再描画のたびにモデルを呼ばない
const explanations = new Map<string, Promise<Explanation | undefined>>()

// sandbox に弾かれた直近の Bash 呼び出し (新しいものが末尾)
type Denial = { command: string; lines: string[]; at: number }
const denials: Denial[] = []

const SANDBOX_HINT = /Operation not permitted|deny (network|file)|sandbox_violations|sandbox/i

const remember = <K, V>(map: Map<K, V>, key: K, value: V, max = 50) => {
  map.set(key, value)
  if (map.size > max) {
    const oldest = map.keys().next().value
    if (oldest !== undefined) map.delete(oldest)
  }
}

const parse = (text: string): Explanation | undefined => {
  const [summary, ...details] = text
    .split('\n')
    .map(l => l.trim())
    .filter(l => l !== '')
  return summary ? { summary, details } : undefined
}

const explain = (
  $: EngineInterface,
  id: string,
  command: string,
  description: string | undefined,
  outsideSandbox: boolean,
): Promise<Explanation | undefined> => {
  const hit = explanations.get(id)
  if (hit) return hit
  const prompt = [
    description ? `Claude による説明: ${description}` : '',
    outsideSandbox ? 'このコマンドは sandbox の外で実行される。' : '',
    'コマンド:',
    command,
  ]
    .filter(Boolean)
    .join('\n')
  const reply = $.model
    .complete({ model: 'haiku', system: SYSTEM, prompt, effort: 'low', maxTokens: 500, timeoutMs: 15000 })
    .then((r: ModelCompleteResult) => (r.isAnswered ? parse(r.text) : undefined))
    .catch(() => undefined)
    .then(x => x ?? (description ? { summary: description, details: [] } : undefined))
  remember(explanations, id, reply)
  return reply
}

// 同じコマンドの拒否を優先し、無ければ 10 分以内の直近の拒否を返す
const findDenial = (command: string): { denial: Denial; isSame: boolean } | undefined => {
  const recent = denials.filter(d => Date.now() - d.at < 10 * 60 * 1000)
  const same = recent.findLast(d => d.command.trim() === command.trim())
  if (same) return { denial: same, isSame: true }
  const last = recent.at(-1)
  return last ? { denial: last, isSame: false } : undefined
}

const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

export const register: Register = on => {
  // sandbox 内で実行して弾かれた Bash を覚える
  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.dangerouslyDisableSandbox !== true && typeof ran.text === 'string' && SANDBOX_HINT.test(ran.text)) {
      const lines = ran.text
        .split('\n')
        .filter(l => SANDBOX_HINT.test(l) && !/^<\/?sandbox_violations>$/.test(l.trim()))
        .slice(0, 3)
        .map(l => clip(l.trim(), 160))
      denials.push({ command: e.command, lines, at: Date.now() })
      if (denials.length > 20) denials.shift()
    }
    return ran
  }).catch(($, e, next) => next(e))

  // 承認ダイアログ: 1 行の要約と sandbox 外実行の警告
  on('ui.render', { component: 'Ask' }, async ($, e, next) => {
    const { tool, input, tool_use_id } = e.props
    if (tool !== 'Bash') return next(e)
    const { command, description, dangerouslyDisableSandbox } = (input ?? {}) as {
      command?: unknown
      description?: unknown
      dangerouslyDisableSandbox?: unknown
    }
    if (typeof command !== 'string' || command === '') return next(e)
    const desc = typeof description === 'string' ? description : undefined
    const outside = dangerouslyDisableSandbox === true
    const denied = outside ? findDenial(command) : undefined

    const ex = await explain($, tool_use_id, command, desc, outside)
    if (!ex && !outside) return next(e)

    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box flexDirection="column">
        <Box flexDirection="column" borderStyle="round" borderColor={outside ? 'warning' : 'permission'} paddingX={1}>
          {ex ? <Text bold>{ex.summary}</Text> : null}
          {outside ? (
            <Text color="warning">
              ⚠ sandbox の外で実行します
              {denied ? (denied.isSame ? ' (sandbox に拒否された同じコマンドの再実行)' : ' (直前に別のコマンドが sandbox に拒否されています)') : ''}
            </Text>
          ) : null}
          {denied
            ? denied.denial.lines.map((l, i) => (
                <Text key={`d${i}`} dimColor>
                  {'  '}
                  {l}
                </Text>
              ))
            : null}
          {ex && ex.details.length > 0 ? <Text dimColor>詳細: ctrl+o の展開表示でツール行の下に出ます</Text> : null}
        </Box>
        {await next(e)}
      </Box>
    )
  }).catch(($, e, next) => next(e))

  // ツール行: 展開表示 (ctrl+o) のときだけ詳細を出す
  on('ui.render', { component: 'ToolUse' }, async ($, e, next) => {
    const row = await next(e)
    if (e.props.tool !== 'Bash' || e.props.isExpanded !== true) return row
    const pending = explanations.get(e.props.tool_use_id)
    const ex = pending ? await pending : undefined
    if (!ex || ex.details.length === 0) return row

    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box flexDirection="column">
        {row}
        <Box flexDirection="column" borderStyle="round" borderColor="subtle" paddingX={1}>
          <Text bold>{ex.summary}</Text>
          {ex.details.map((l, i) => (
            <Text key={String(i)}>{l}</Text>
          ))}
        </Box>
      </Box>
    )
  }).catch(($, e, next) => next(e))
}
