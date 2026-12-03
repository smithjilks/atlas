// A load test of Ask through the gateway: members of one seeded workspace asking questions, a few
// of them often (so the answer cache gets its real share) and the rest rarely.
//
//   make load-test                       # 20 virtual users for 2 minutes against localhost:8080
//   make load-test vus=50 duration=5m
//
// Needs the stack running and `make seed` done. With STAND_IN_URL set, the workspace is pointed
// at the stand-in model first, so a run costs nothing: start it in ai-service/ with
// `uv run python -m tests.fake_model --host 0.0.0.0 --port 11436`, then run
// `STAND_IN_URL=http://host.docker.internal:11436 make load-test`. Without it, the workspace
// answers with the model it is set to (and its provider bills for it).
//
// Every virtual user is the seed user, pausing 1-3 s between questions. Per-user and
// per-workspace rate limits apply: 429s are counted as "throttled", not as failures. Raise
// ATLAS_QUERY_* and ATLAS_WORKSPACE_QUERY_* on the gateway to load the AI service itself.
import { check, sleep } from "k6"
import http from "k6/http"
import { Counter, Rate, Trend } from "k6/metrics"

const GATEWAY = (__ENV.ATLAS_GATEWAY_URL || "http://localhost:8080").replace(/\/$/, "")
const EMAIL = __ENV.ATLAS_SEED_EMAIL || "seed@atlas.test"
const PASSWORD = __ENV.ATLAS_SEED_PASSWORD || "seed documents password"
const WORKSPACE = __ENV.ATLAS_LOAD_WORKSPACE || "Northwind Traders"

// The first few are asked most (Zipf weights), as in a real workspace.
const QUESTIONS = [
  "How many days of annual leave do I get?",
  "What are the core working hours?",
  "Who approves travel expenses?",
  "What is the hotel limit per night in Paris?",
  "How do I report a lost laptop?",
  "When are expense claims paid?",
  "Can I work from another country?",
  "What is the on-call allowance?",
  "How long is the probation period?",
  "Which public holidays do we get?",
  "Why do contractors get less leave than employees?",
  "Compare the travel policy with the expenses policy.",
]
const WEIGHTS = QUESTIONS.map((_, i) => 1 / (i + 1))
const TOTAL = WEIGHTS.reduce((a, b) => a + b, 0)

export const throttled = new Rate("throttled")
export const answerTime = new Trend("answer_time", true)
export const answered = new Counter("answered")

export const options = {
  vus: Number(__ENV.VUS || 20),
  duration: __ENV.DURATION || "2m",
  thresholds: {
    // Answers that weren't throttled: no errors, and p95 within the budget.
    "http_req_failed{type:answer}": ["rate<0.01"],
    "answer_time": [`p(95)<${__ENV.P95_BUDGET_MS || 3000}`],
    // A run where everything was throttled or failed measured nothing.
    "answered": ["count>0"],
  },
}

http.setResponseCallback(http.expectedStatuses(200, 429))

function post(path, body, token) {
  const headers = { "content-type": "application/json" }
  if (token) headers.authorization = `Bearer ${token}`
  return http.post(`${GATEWAY}${path}`, JSON.stringify(body), { headers, tags: { type: "setup" } })
}

export function setup() {
  const signIn = post("/api/auth/sign-in", { email: EMAIL, password: PASSWORD })
  if (signIn.status !== 200) {
    throw new Error(`Sign-in failed (${signIn.status}): run \`make seed\` first`)
  }
  const token = signIn.json("accessToken")
  const tenants = http.get(`${GATEWAY}/api/tenants`, {
    headers: { authorization: `Bearer ${token}` },
  })
  const tenant = tenants.json().find((t) => t.name === WORKSPACE)
  if (!tenant) throw new Error(`No workspace named ${WORKSPACE}`)
  const scoped = post("/api/auth/switch-tenant", { tenantId: tenant.id }, token)
  const workspaceToken = scoped.json("accessToken")
  if (__ENV.STAND_IN_URL) {
    const saved = http.put(
      `${GATEWAY}/api/ai-settings`,
      JSON.stringify({ provider: "OLLAMA", model: "stand-in", baseUrl: __ENV.STAND_IN_URL }),
      {
        headers: {
          "content-type": "application/json",
          authorization: `Bearer ${workspaceToken}`,
        },
      }
    )
    if (saved.status !== 200) {
      throw new Error(`Couldn't choose the stand-in model (${saved.status}): ${saved.body}`)
    }
  }
  return { token: workspaceToken }
}

function pick() {
  let r = Math.random() * TOTAL
  for (let i = 0; i < QUESTIONS.length; i++) {
    r -= WEIGHTS[i]
    if (r <= 0) return QUESTIONS[i]
  }
  return QUESTIONS[QUESTIONS.length - 1]
}

export default function (data) {
  const response = http.post(
    `${GATEWAY}/api/query`,
    JSON.stringify({ question: pick() }),
    {
      headers: {
        "content-type": "application/json",
        authorization: `Bearer ${data.token}`,
      },
      tags: { type: "answer" },
      timeout: "120s",
    }
  )
  throttled.add(response.status === 429)
  if (response.status === 200) {
    answered.add(1)
    answerTime.add(response.timings.duration)
    check(response, { "has an answer": (r) => r.json("answer") !== undefined })
  }
  sleep(1 + Math.random() * 2)
}
