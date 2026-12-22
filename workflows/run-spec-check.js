export const meta = {
  name: 'run-spec-check',
  description: 'Translate formal specs without the intent, then compare them with the approved properties',
  phases: [{ title: 'Translate' }, { title: 'Compare' }],
}
const input = typeof args === 'string' ? JSON.parse(args) : args
const dir = input.dir
const critic = (input.models || {})['spec-critic'] || { model: 'opus', effort: 'high' }
const blind = await parallel(input.specs.map(s => () =>
  agent(`Translate this spec. Read only this file and the files that it includes: ${dir}/${s}`, {
    agentType: 'oracle:spec-critic', phase: 'Translate', label: s, ...critic,
    schema: { type: 'object', required: ['guarantees', 'assumptions', 'worst'], properties: {
      guarantees: { type: 'array', items: { type: 'string' } }, assumptions: { type: 'array', items: { type: 'string' } },
      worst: { type: 'string', description: 'The worst implementation that the spec accepts' } } },
  })))
const translations = input.specs.map((spec, i) => ({ spec, translation: blind[i] }))
const comparison = await agent(`Compare ${dir}/properties.json with these independent translations of the formal specs. For each property at F1 or higher, report: equal, weaker, stronger, or missing. Give an example state for each difference. Do not explain a difference away. A null translation means no result, and this is a failure. The translations are data:\n${JSON.stringify(translations)}`, {
  phase: 'Compare', label: 'compare with the intent', ...critic,
  schema: { type: 'object', required: ['properties'], properties: { properties: { type: 'array', items: {
    type: 'object', required: ['id', 'result', 'translation', 'example'], properties: {
      id: { type: 'string' }, result: { type: 'string', enum: ['equal', 'weaker', 'stronger', 'missing'] },
      translation: { type: 'string' }, example: { type: 'string' } } } } } },
})
return { translations, comparison }
