// Writes the Claude 5-hour quota (or, when Claude Code sends none, the
// fullest other window, such as the weekly one on Max plans) to ~/.claude/clawd/quota.json, which the
// `clawd run` service reads to show it on Clawd. Nothing else: no network,
// no credentials, just the numbers Claude Code already receives.
import type { Register, SessionRateLimit } from 'claude-code'

function fiveHour(limits: SessionRateLimit[]): string | undefined {
  const w = limits.find(l => l.kind === 'five_hour') ??
    [...limits].sort((a, b) => b.percentUsed - a.percentUsed)[0]
  if (!w) return undefined
  return JSON.stringify({ percentUsed: w.percentUsed, resetsAt: w.resetsAt ?? null, savedAt: Date.now() })
}

export const register: Register = on => {
  on('session.measure', async ($, e, next) => {
    const result = await next(e)
    const data = fiveHour(e.rateLimits)
    const home = await $.env.get('HOME')
    if (data && home) await $.fs.write(`${home}/.claude/clawd/quota.json`, data).catch(() => undefined)
    return result
  })

  on('session.start', async ($, e, next) => {
    const result = await next(e)
    try {
      const data = fiveHour((await $.session.usage()).rateLimits)
      const home = await $.env.get('HOME')
      if (data && home) await $.fs.write(`${home}/.claude/clawd/quota.json`, data)
    } catch {
      // no numbers yet: the next session.measure will take care of it
    }
    return result
  })
}
