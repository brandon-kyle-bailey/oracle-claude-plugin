// Runs the workflow scripts with a simulated agent runtime. Run: node tests/test_workflows.mjs
import fs from 'node:fs'; import assert from 'node:assert'
const F = Object.getPrototypeOf(async function () {}).constructor, dir = new URL('../workflows/', import.meta.url)
const parallel = fs_ => Promise.all(fs_.map(f => f().catch(() => null)))
const run = (n, args, agent) => new F('args', 'agent', 'parallel', fs.readFileSync(new URL(n, dir), 'utf8').replace('export const meta', 'const meta'))(args, agent, parallel)
const ticket = { id: 'T-001', worktree: '/w', assurance: 'F2', tdd: true, lenses: ['correctness', 'security'] }
const input = { initiative: 'x', dir: '/c/x', maxRepairs: 2, tickets: [ticket] }
const sim = over => { const log = []; return [log, async (p, o) => { const k = o.agentType.split(':')[1]; log.push(k)
  const v = over[k]; return v ? v(log.filter(x => x === k).length, p) : k === 'reviewer' ? { blocking: [] } : { ok: true, summary: 's', url: 'u' } }] }
let [log, a] = sim({}); let r = await run('run-delivery.js', JSON.stringify(input), a)
assert.equal(r[0].status, 'draft PR'); assert.deepEqual(log, ['test-author', 'proof-engineer', 'engineer', 'reviewer', 'reviewer', 'clerk']);
[log, a] = sim({ reviewer: n => ({ blocking: n === 1 ? ['bug'] : [] }) }); r = await run('run-delivery.js', input, a); assert.equal(r[0].status, 'draft PR'); assert.equal(r[0].repairs, 1);
[log, a] = sim({ reviewer: () => ({ blocking: ['bug'] }) }); r = await run('run-delivery.js', input, a)
assert.equal(r[0].stage, 'repair limit'); assert.equal(log.filter(x => x === 'engineer').length, 3); assert(!log.includes('clerk'));
[log, a] = sim({ reviewer: () => null }); r = await run('run-delivery.js', input, a); assert.equal(r[0].status, 'stopped');
[log, a] = sim({ 'proof-engineer': () => ({ ok: false, summary: 'no proof' }) }); r = await run('run-delivery.js', input, a); assert.equal(r[0].stage, 'prove'); assert(!log.includes('engineer'))
r = await run('run-panel.js', { dir: '/c/x', gate: 'G3' }, async (p, o) => o.label === 'read the policy' ? { advisors: ['SRE'], docs: ['rfc.md'] } : o.agentType ? null : p)
assert.equal(r.panel.length, 2); assert.equal(r.panel[0].recommendation, 'no result')
r = await run('run-spec-check.js', { dir: '/c/x', specs: ['specs/a.dfy'] }, async (p, o) => { if (o.agentType) assert(!p.includes('properties.json')); return { ok: 1 } }); assert.equal(r.translations.length, 1)
// Models: the engineer starts on the policy model, and a repair or a critical ticket uses the stronger model.
const M = { engineer: { model: 'sonnet', effort: 'high' }, 'test-author': { model: 'sonnet', effort: 'high' }, reviewer: { model: 'opus', effort: 'high' }, clerk: { model: 'haiku', effort: 'low' }, escalation: { model: 'opus', effort: 'high' } }
const used = async (assurance, models) => { const u = [], n = { r: 0 }; await run('run-delivery.js', { ...input, models, tickets: [{ ...ticket, assurance, lenses: ['correctness'] }] }, async (p, o) => { const k = o.agentType.split(':')[1]; u.push(k + ':' + o.model)
  return k === 'reviewer' ? { blocking: n.r++ ? [] : ['bug'] } : { ok: true, summary: 's' } }); return u.join(' ') }
assert.equal(await used('F0', M), 'test-author:sonnet engineer:sonnet reviewer:opus engineer:opus reviewer:opus clerk:haiku')
assert.match(await used('F1', M), /^test-author:opus engineer:opus /)
assert.match(await used('F1', { ...M, engineer: { model: 'fable' } }), /engineer:fable/)
console.log('workflow tests pass')
