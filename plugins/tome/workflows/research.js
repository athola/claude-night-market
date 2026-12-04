// Tome's channel fan-out as one barrier, then a synthesis.
//
// The barrier is deliberate here, unlike most fan-outs. Synthesis needs every
// channel at once: it deduplicates findings that several channels returned,
// and it has to report which channels came back empty, which is only knowable
// once they all have.
//
// This does not replace Skill(tome:research-playbook). The skill owns domain
// classification, channel weights, session state, citation formatting and the
// memory-palace export. This script owns the part that is only dispatch.
//
// The harness also bundles /deep-research over a similar channel set. Prefer
// it for a one-off question. Prefer this when the result has to land in a tome
// session with weights, TRIZ and an export path.

export const meta = {
  name: 'research',
  description:
    'Fan out one research question across tome channels and merge the findings into a ranked, per-channel report',
  whenToUse:
    'Run from /tome:research-session once the topic is classified and the channel plan exists. Requires an explicit request: a workflow never starts unasked. args carry topic, channels (code|discourse|academic|web|triz), domain, trizDepth, trizAnalysis (the JSON of tome.channels.triz analyze) and entities (the products, projects or methods the question names). Returns findings for the skill to rank, cite and store. It writes nothing.',
  phases: [
    { title: 'Channels', detail: 'one agent per selected channel' },
    { title: 'Gap fill', detail: 'search each named entity no channel covered' },
    { title: 'Synthesis', detail: 'merge, dedupe, and say which channels were empty' },
  ],
}

const input = args || {}

if (!input.topic) {
  log('research.js started with no topic')
  return {
    started: false,
    reason: 'no-topic',
    next: 'This workflow needs a classified topic and a channel plan. Run /tome:research-session, which classifies the domain and picks channels before dispatching. Do not improvise a plan here.',
  }
}

const CHANNELS = [
  { key: 'code', agentType: 'tome:code-searcher', brief: 'Search GitHub for real implementations, libraries and prior art. Report repositories with what each one actually does.' },
  { key: 'discourse', agentType: 'tome:discourse-scanner', brief: 'Scan Hacker News, Lobsters, Reddit and practitioner blogs for experience reports. Keep contrarian views rather than smoothing them.' },
  { key: 'academic', agentType: 'tome:literature-reviewer', brief: 'Search arXiv and Semantic Scholar. Prefer papers whose abstract states a measured result over ones that survey.' },
  { key: 'web', agentType: 'tome:web-searcher', brief: 'Search the open web for vendor documentation, standards, comparisons and news. Prefer primary sources over summaries of them, and say which tool retrieved each page.' },
  { key: 'triz', agentType: 'tome:triz-analyst', brief: 'Find the technical contradiction, then look for how an adjacent field resolved the same shape. State the bridge mapping explicitly.' },
]

const wanted = Array.isArray(input.channels) ? input.channels : ['code', 'discourse']
const selected = CHANNELS.filter((c) => wanted.includes(c.key))

if (!selected.length) {
  return { started: false, reason: 'no-channels', next: 'No known channel was requested. Known channels: code, discourse, academic, web, triz.' }
}

const skipped = CHANNELS.filter((c) => !selected.includes(c)).map((c) => c.key)
if (skipped.length) log(`not searching: ${skipped.join(', ')}`)

const FINDINGS = {
  type: 'object',
  required: ['searched', 'queries', 'findings'],
  properties: {
    searched: { type: 'string' },
    // parse_envelope builds the canary record only from this list. Free
    // text in `searched` once left four controlled channels reading as
    // uncontrolled (session 50259bc3).
    queries: {
      type: 'array',
      items: {
        type: 'object',
        required: ['query', 'source', 'result_count'],
        properties: {
          query: { type: 'string' },
          source: { type: 'string' },
          result_count: { type: 'integer' },
          error: { type: 'string' },
        },
      },
    },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        required: ['title', 'url', 'why'],
        properties: {
          title: { type: 'string' },
          url: { type: 'string' },
          why: { type: 'string' },
        },
      },
    },
  },
}

phase('Channels')

const domain = input.domain ? ` Domain: ${input.domain}.` : ''
const depth = input.trizDepth ? ` TRIZ depth: ${input.trizDepth}.` : ''
// The script has no shell, so the skill runs `tome.channels.triz analyze`
// and passes its JSON; only the triz channel reads it.
const trizAnalysis = (c) =>
  c.key === 'triz' && input.trizAnalysis
    ? `\n\nTRIZ analysis (tome.channels.triz analyze):\n${typeof input.trizAnalysis === 'string' ? input.trizAnalysis : JSON.stringify(input.trizAnalysis)}`
    : ''

// This prompt carries no channel card (render_card needs Python), so each
// retrieval agent file must carry its own positive-control procedure.
const returned = await parallel(
  selected.map((c) => () =>
    agent(`${c.brief}\n\nTopic: ${input.topic}.${domain}${depth}${trizAnalysis(c)}\n\nRecord what you searched for, even when you find nothing. An empty channel and a broken channel must not look alike. Put each query in queries with its source and result count. Put your positive control first, with source canary.`, {
      label: `channel:${c.key}`,
      phase: 'Channels',
      agentType: c.agentType,
      schema: FINDINGS,
    }).then((r) => ({ channel: c.key, result: r })),
  ),
)

// A named option no channel touched gets its own search. A 2026-10-05 run
// ruled Beartooth out with no search behind it, because no channel happened
// to cover it and nothing checked. Coverage is a case-insensitive mention in
// a finding or in what a channel says it searched, as a whole word: "Go"
// inside groups.google.com is not a search for Go.
const entities = Array.isArray(input.entities)
  ? input.entities.filter((e) => typeof e === 'string' && e.trim())
  : []
const REGEX_SPECIAL = /[.*+?^${}()|[\]\\]/g
const mentions = (results, name) => {
  const escaped = String(name).replace(REGEX_SPECIAL, '\\$&')
  const word = new RegExp('(?<![\\p{L}\\p{N}_])' + escaped + '(?![\\p{L}\\p{N}_])', 'iu')
  return results.some(({ result }) =>
    word.test(String(result.searched || '')) ||
    result.findings.some((f) => word.test(`${f.title} ${f.url} ${f.why}`)),
  )
}
const answered = returned.filter((r) => r && r.result)
const failed = selected
  .map((c) => c.key)
  .filter((key) => !answered.some((r) => r.channel === key))
const uncovered = entities.filter((e) => !mentions(answered, e))

if (uncovered.length) {
  phase('Gap fill')
  const gap = await agent(
    `Topic: ${input.topic}.${domain}\n\nNo research channel covered these named options: ${uncovered.join(', ')}. Search each one by name: what it is, measured figures, and limits. Report a finding per option, and say plainly for any option you could not find.`,
    { label: 'gap-fill', phase: 'Gap fill', agentType: 'tome:web-searcher', schema: FINDINGS },
  )
  // A gap-fill agent that returned nothing is a failed search, not an
  // empty one: name it, and its entities stay in `unsearched`. It is filed
  // as 'gap-fill', not as a channel the caller never selected.
  if (gap) answered.push({ channel: 'gap-fill', result: gap })
  else failed.push('gap-fill')
}

phase('Synthesis')

const unsearched = entities.filter((e) => !mentions(answered, e))
const empty = answered.filter((r) => r.result.findings.length === 0).map((r) => r.channel)

// Dedupe by URL across channels, in plain code: this is arithmetic, and a
// finding corroborated by two channels is stronger than one that is not.
const byUrl = new Map()
for (const { channel, result } of answered) {
  for (const f of result.findings) {
    const seen = byUrl.get(f.url)
    if (seen) {
      if (!seen.channels.includes(channel)) seen.channels.push(channel)
    } else {
      byUrl.set(f.url, { ...f, channels: [channel] })
    }
  }
}

const findings = [...byUrl.values()].sort((a, b) => b.channels.length - a.channels.length)

const channelsAnswered = answered.filter((r) => r.channel !== 'gap-fill').length
const gapNote = channelsAnswered < answered.length ? ', plus a gap fill' : ''
log(`${findings.length} findings from ${channelsAnswered} of ${selected.length} channels${gapNote}`)

// One envelope per answering agent, in the shape parse_envelope reads.
// Findings are reduced to URLs: the parser needs their count, and the full
// records are already in `findings` above.
const envelopes = answered.map(({ channel, result }) => ({
  channel,
  queries: Array.isArray(result.queries) ? result.queries : [],
  findings: result.findings.map((f) => ({ url: f.url })),
}))

return {
  topic: input.topic,
  findings,
  envelopes,
  coverage: {
    searched: answered.map((r) => ({ channel: r.channel, query: r.result.searched })),
    empty,
    failed,
    skipped,
    unsearched,
  },
  next: 'Rank, cite and store these through Skill(tome:research-playbook). An empty channel is reported above with what it searched for, so a thin topic and a broken channel stay distinguishable.',
}
