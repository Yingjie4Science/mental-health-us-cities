export const meta = {
  name: 'task-review',
  description: 'Run independent project tasks: worker agent does each, expert agents review it, worker revises until accepted or rounds run out',
  whenToUse: 'The coordinator has 1-4 independent, well-scoped tasks (each with its own output files) that should each be done by a worker agent and checked by expert reviewer agents.',
  phases: [
    { title: 'Work', detail: 'one worker agent per task' },
    { title: 'Review', detail: 'expert reviewers check each task independently' },
    { title: 'Revise', detail: 'worker fixes blocking and major issues, then re-review' },
  ],
}

// args = {
//   max_rounds: 2,                       // review rounds per task (1 = no revision)
//   tasks: [{
//     id: 'T1-short-name',               // also used in report file names
//     worker: 'data-analyst' | 'literature-scout' | 'methods-writer',
//     brief: 'what to do, inputs, decisions to respect',
//     outputs: ['data/derived/x.csv', 'docs/tasks/reports/T1-short-name_report.md'],
//     reviewers: ['reviewer-stats', 'reviewer-urban-forestry', ...],
//     checks: 'optional: specific things the reviewers must verify',
//   }],
// }

const WORKERS = ['data-analyst', 'literature-scout', 'methods-writer']
const REVIEWERS = ['reviewer-stats', 'reviewer-urban-forestry', 'reviewer-epi', 'reviewer-equity-policy', 'reviewer-citations']

const WORK = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['done', 'partial', 'blocked'] },
    summary: { type: 'string' },
    outputs: { type: 'array', items: { type: 'string' } },
    key_numbers: {
      type: 'array',
      items: {
        type: 'object',
        properties: { name: { type: 'string' }, value: { type: 'string' }, source: { type: 'string' } },
        required: ['name', 'value', 'source'],
      },
    },
    open_questions: { type: 'array', items: { type: 'string' } },
    started: { type: 'string', description: 'from `date`, or "unknown"' },
    finished: { type: 'string', description: 'from `date`, or "unknown"' },
  },
  required: ['status', 'summary', 'outputs', 'key_numbers', 'open_questions', 'started', 'finished'],
}

const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['accept', 'revise', 'reject'] },
    summary: { type: 'string' },
    issues: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['blocking', 'major', 'minor'] },
          where: { type: 'string' },
          problem: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'where', 'problem', 'fix'],
      },
    },
    checks_run: { type: 'array', items: { type: 'string' }, description: 'each check with your value vs the worker value' },
    not_checked: { type: 'array', items: { type: 'string' } },
  },
  required: ['verdict', 'summary', 'issues', 'checks_run', 'not_checked'],
}

const tasks = (args && args.tasks) || []
const maxRounds = Math.max(1, Math.min(3, (args && args.max_rounds) || 2))
if (!tasks.length) throw new Error('args.tasks is empty')
for (const t of tasks) {
  if (!t.id || !t.brief || !t.worker) throw new Error(`task missing id, brief or worker: ${JSON.stringify(t).slice(0, 200)}`)
  if (!WORKERS.includes(t.worker)) throw new Error(`unknown worker ${t.worker} in ${t.id}`)
  const bad = (t.reviewers || []).filter(r => !REVIEWERS.includes(r))
  if (bad.length) throw new Error(`unknown reviewer(s) ${bad.join(', ')} in ${t.id}`)
  if (!(t.reviewers || []).length) throw new Error(`task ${t.id} has no reviewers`)
}
const ids = tasks.map(t => t.id)
if (new Set(ids).size !== ids.length) throw new Error('task ids must be unique')

function workPrompt(t) {
  return [
    `TASK ID: ${t.id}`,
    `You are working on one task of a larger batch; other agents work on other tasks at the same time, so touch only your outputs.`,
    `\nBRIEF:\n${t.brief}`,
    `\nOUTPUTS YOU OWN (write only these, plus scratch files in a temp folder):\n${(t.outputs || []).map(o => '- ' + o).join('\n') || '- docs/tasks/reports/' + t.id + '_report.md'}`,
    `\nRun \`date\` at the start and the end and report both.`,
  ].join('\n')
}

function reviewPrompt(t, work, reviewer, round) {
  return [
    `TASK ID: ${t.id} — review round ${round}. You are ${reviewer}. Review independently; do not assume the worker is right.`,
    `\nTHE BRIEF THE WORKER WAS GIVEN:\n${t.brief}`,
    `\nFILES TO REVIEW:\n${(work.outputs && work.outputs.length ? work.outputs : (t.outputs || [])).map(o => '- ' + o).join('\n')}`,
    `\nNUMBERS THE WORKER CLAIMS (verify the important ones yourself):\n${(work.key_numbers || []).map(k => `- ${k.name} = ${k.value} (source: ${k.source})`).join('\n') || '- none listed'}`,
    t.checks ? `\nTHE COORDINATOR ASKS YOU TO CHECK IN PARTICULAR:\n${t.checks}` : '',
    `\nStay within your expertise. Do not modify project files.`,
  ].join('\n')
}

function revisePrompt(t, work, reviews, round) {
  const issues = reviews.flatMap(r => (r.review.issues || [])
    .filter(i => i.severity !== 'minor')
    .map(i => `- [${r.reviewer} · ${i.severity}] ${i.where}: ${i.problem} → fix: ${i.fix}`))
  const minor = reviews.flatMap(r => (r.review.issues || [])
    .filter(i => i.severity === 'minor')
    .map(i => `- [${r.reviewer}] ${i.where}: ${i.problem} → ${i.fix}`))
  return [
    `TASK ID: ${t.id} — revision after review round ${round}.`,
    `\nORIGINAL BRIEF:\n${t.brief}`,
    `\nYOUR PREVIOUS RESULT:\nstatus ${work.status}; outputs ${(work.outputs || []).join(', ')}\n${work.summary}`,
    `\nFIX EVERY ONE OF THESE (blocking and major):\n${issues.join('\n') || '- none'}`,
    minor.length ? `\nMinor (fix if quick):\n${minor.join('\n')}` : '',
    `\nIf you disagree with an issue, do not ignore it: explain why with evidence in a "Revisions" section of your report.`,
    `Touch only your outputs:\n${(t.outputs || []).map(o => '- ' + o).join('\n')}`,
    `Run \`date\` at the start and the end and report both.`,
  ].join('\n')
}

async function runTask(t) {
  const history = []
  let work = await agent(workPrompt(t), { label: `${t.id} · ${t.worker}`, phase: 'Work', agentType: t.worker, schema: WORK })
  if (!work) return { id: t.id, final: 'worker_failed', rounds: 0, history }
  if (work.status === 'blocked') return { id: t.id, final: 'blocked', rounds: 0, work, history }

  for (let round = 1; round <= maxRounds; round++) {
    const reviews = (await parallel(t.reviewers.map(r => () =>
      agent(reviewPrompt(t, work, r, round), { label: `${t.id} · ${r} · r${round}`, phase: 'Review', agentType: r, schema: REVIEW })
        .then(review => ({ reviewer: r, review }))
    ))).filter(Boolean)
    const missing = t.reviewers.filter(r => !reviews.find(x => x.reviewer === r && x.review))
    const done = reviews.filter(x => x.review)
    history.push({ round, work_summary: work.summary, reviews: done, missing })

    if (missing.length) {
      log(`${t.id}: reviewer(s) ${missing.join(', ')} returned nothing in round ${round}; leaving it to the coordinator`)
      return { id: t.id, final: 'needs_coordinator', reason: `no result from ${missing.join(', ')}`, rounds: round, work, history }
    }
    if (done.some(x => x.review.verdict === 'reject')) {
      return { id: t.id, final: 'rejected', rounds: round, work, history }
    }
    if (done.every(x => x.review.verdict === 'accept')) {
      log(`${t.id}: accepted in round ${round}`)
      return { id: t.id, final: 'accepted', rounds: round, work, history }
    }
    if (round === maxRounds) break
    log(`${t.id}: revision requested in round ${round}`)
    const revised = await agent(revisePrompt(t, work, done, round), { label: `${t.id} · ${t.worker} · revise ${round}`, phase: 'Revise', agentType: t.worker, schema: WORK })
    if (!revised) return { id: t.id, final: 'worker_failed', rounds: round, work, history }
    work = revised
  }
  return { id: t.id, final: 'needs_coordinator', reason: `still not accepted after ${maxRounds} round(s)`, rounds: maxRounds, work, history }
}

log(`${tasks.length} task(s), up to ${maxRounds} review round(s) each`)
const results = await pipeline(tasks, t => runTask(t))
return results.map((r, i) => r || { id: tasks[i].id, final: 'worker_failed', rounds: 0, history: [] })
