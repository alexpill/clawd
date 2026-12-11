// Écrit le quota Claude sur 5 h dans ~/.claude/clawd/quota.json, que le
// service `clawd run` lit pour l'afficher sur Clawd. Rien d'autre : pas de
// réseau, pas d'identifiant, juste les chiffres que Claude Code reçoit déjà.
import type { Register, SessionRateLimit } from 'claude-code'

function fiveHour(limits: SessionRateLimit[]): string | undefined {
  const w = limits.find(l => l.kind === 'five_hour')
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
      // pas encore de chiffres : le prochain session.measure s'en chargera
    }
    return result
  })
}
