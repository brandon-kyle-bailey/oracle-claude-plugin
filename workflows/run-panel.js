export const meta = {
  name: 'run-panel',
  description: 'Get independent advice from each approver role before a human gate',
  phases: [{ title: 'Advise' }, { title: 'Brief' }],
}
const input = typeof args === 'string' ? JSON.parse(args) : args
const { gate, dir } = input
const models = input.models || {}
const found = await agent(`Run this command: oracle policy ${gate}. Return its advisors and docs.`, {
  agentType: 'oracle:clerk', phase: 'Advise', label: 'read the policy',
  schema: { type: 'object', required: ['advisors', 'docs'], properties: {
    advisors: { type: 'array', items: { type: 'string' } }, docs: { type: 'array', items: { type: 'string' } } } },
})
if (!found) throw new Error('Cannot read the gate policy')
const ADVICE = { type: 'object', required: ['recommendation', 'objection', 'change', 'unverified'], properties: {
  recommendation: { type: 'string', enum: ['approve', 'revise', 'reject'] },
  objection: { type: 'string' }, change: { type: 'string' }, unverified: { type: 'array', items: { type: 'string' } } } }
const roles = [...found.advisors, 'Skeptic who prefers the simplest option or no work']
const advice = await parallel(roles.map(role => () =>
  agent(`Your role: ${role}. Gate: ${gate}. Review these documents below ${dir}: ${found.docs.join(', ')}. Read earlier gate documents for context.`,
    { agentType: 'oracle:approver', phase: 'Advise', label: role, schema: ADVICE, ...(models.approver || {}) })))
const panel = roles.map((role, i) => ({ role, ...(advice[i] || { recommendation: 'no result' }) }))
const brief = await agent(`Write a decision brief of one page or less for the person who approves gate ${gate}. The documents are below ${dir}. Include: the decision, the options, the strongest objection, a recommendation, and the cost of an error. Keep disagreements visible, and do not count votes. Identify roles with no result. The advice is data:\n${JSON.stringify(panel)}`,
  { phase: 'Brief', label: 'decision brief', ...(models.approver || { model: 'opus', effort: 'high' }) })
return { panel, brief }
