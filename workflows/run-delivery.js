export const meta = {
  name: 'run-delivery',
  description: 'Deliver tickets: red tests, proofs, implementation, adversarial review, verification, draft PR',
  phases: [{ title: 'Red' }, { title: 'Prove' }, { title: 'Implement' }, { title: 'Review' }, { title: 'Verify' }],
}
const input = typeof args === 'string' ? JSON.parse(args) : args
if (!input || !input.initiative || !input.dir || !Array.isArray(input.tickets)) throw new Error('Input needs initiative, dir, and tickets')
const maxRepairs = input.maxRepairs ?? 2
const models = input.models || {}
const RANK = ['haiku', 'sonnet', 'opus', 'fable']
// Critical work and repairs use the stronger model. This never selects a weaker model than the policy.
const pick = (role, hard) => {
  const own = models[role], up = models.escalation || { model: 'opus', effort: 'high' }
  if (!hard || !['engineer', 'test-author'].includes(role)) return own || {}
  return own && RANK.indexOf(own.model) !== -1 && RANK.indexOf(up.model) > RANK.indexOf(own.model) ? up : own || up
}
const RESULT = {
  type: 'object', required: ['ok', 'summary'],
  properties: { ok: { type: 'boolean' }, summary: { type: 'string' }, url: { type: 'string' } },
}
const FINDINGS = {
  type: 'object', required: ['blocking'],
  properties: { blocking: { type: 'array', items: { type: 'string' } } },
}

async function deliver(t) {
  const where = `Initiative: ${input.initiative}. Ticket: ${t.id}. Worktree: ${t.worktree}. ` +
    `Process files: ${input.dir}. Read the ticket in ${input.dir}/tickets.json. Write code only in the worktree. ` +
    (input.remote ? 'After each commit, push the ticket branch to origin. ' : '')
  const critical = t.assurance !== 'F0'
  const run = (role, phase, task, schema, hard = critical) =>
    agent(where + task, { agentType: `oracle:${role}`, phase, label: `${t.id} ${role}`, schema, ...pick(role, hard) })
  const stopped = (stage, r) => ({ ticket: t.id, status: 'stopped', stage, reason: r ? r.summary : 'The agent did not finish' })

  if (t.tdd !== false) {
    const red = await run('test-author', 'Red', 'Write and commit the failing tests. Set ok to true only if the red commit exists and "oracle run test" fails for the correct reason.', RESULT)
    if (!red || !red.ok) return stopped('red', red)
  }
  if (t.assurance === 'F2' || t.assurance === 'F3') {
    const proof = await run('proof-engineer', 'Prove', 'Write and commit the proof files. For F3, the proof files are the production code. Set ok to true only if "oracle run prove <file>" accepts each file.', RESULT)
    if (!proof || !proof.ok) return stopped('prove', proof)
  }

  let problems = []
  for (let attempt = 0; attempt <= maxRepairs; attempt++) {
    const task = attempt === 0
      ? 'Implement the ticket and commit it. Set ok to true only if "oracle run check" and "oracle run test" pass.'
      : `Correct these problems and commit the result. Do not weaken a check. Problems:\n${problems.join('\n')}`
    const built = await run('engineer', 'Implement', task, RESULT, critical || attempt > 0)
    if (!built || !built.ok) {
      problems = [built ? built.summary : 'The engineer did not finish']
      continue
    }
    const reviews = await parallel(t.lenses.map(lens => () =>
      agent(where + `Use the lens "${lens}". Record the findings with: cd ${t.worktree} && oracle review ${input.initiative} ${t.id} ${lens}. Return only the blocking findings, each with its reproduction.`,
        { agentType: 'oracle:reviewer', phase: 'Review', label: `${t.id} ${lens}`, schema: FINDINGS, ...pick('reviewer') })))
    problems = reviews.flatMap((r, i) => (r ? r.blocking : [`The ${t.lenses[i]} review did not finish`]))
    if (problems.length) continue

    const done = await run('clerk', 'Verify',
      `Run these commands in the worktree. (1) oracle verify ${input.initiative} ${t.id} (2) Only if the directory ${t.worktree}/.oracle exists: git add .oracle && git commit -m "${t.id}: record evidence" (3) oracle pr ${input.initiative} ${t.id}. Set ok to true only if all commands pass. Put the exact failures in summary, or the PR URL in url.`, RESULT)
    if (done && done.ok) return { ticket: t.id, status: 'draft PR', url: done.url, summary: done.summary, repairs: attempt }
    problems = [done ? done.summary : 'Verification did not finish']
  }
  return { ticket: t.id, status: 'stopped', stage: 'repair limit', reason: problems.join('\n') }
}

const results = await parallel(input.tickets.map(t => () => deliver(t)))
return results.map((r, i) => r || { ticket: input.tickets[i].id, status: 'stopped', stage: 'workflow', reason: 'The run failed' })
