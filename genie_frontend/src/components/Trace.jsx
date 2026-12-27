import { label } from '../format'
import { CheckIcon, ChevronIcon, ShieldIcon } from './Icons'

const describeArgs = (args) => Object.entries(args || {})
  .filter(([, value]) => value !== false && value !== 'rating')
  .map(([name, value]) => `${label(name)}: ${value}`).join(', ')

/** Exactly which tools ran for this reply, and anything the safety rules stopped. */
export default function Trace({ tools, metrics }) {
  if (!tools?.length) return null
  const stopped = tools.filter((t) => !t.ok).length
  return (
    <details className="trace">
      <summary>
        {stopped > 0 ? <ShieldIcon /> : <CheckIcon />}
        {tools.length} {tools.length === 1 ? 'step' : 'steps'}
        {metrics && ` in ${metrics.ms < 1000 ? `${metrics.ms} ms` : `${(metrics.ms / 1000).toFixed(1)} s`}`}
        {stopped > 0 && `, ${stopped} stopped by a rule`}
        <ChevronIcon />
      </summary>
      <ol>
        {tools.map((tool, index) => (
          <li key={index} className={tool.ok ? '' : 'stopped'}>
            <div><code>{tool.name}</code><span>{tool.ms} ms</span></div>
            {describeArgs(tool.args) && <p className="trace-args">{describeArgs(tool.args)}</p>}
            <p>{tool.ok ? tool.result : `Stopped (${tool.code}): ${tool.result}`}</p>
          </li>
        ))}
      </ol>
      {metrics && (
        <p className="trace-engine">
          {metrics.engine === 'rules' ? 'Understood with built-in rules, no AI model needed.'
            : `Understood with ${metrics.engine}.`}
        </p>
      )}
    </details>
  )
}
