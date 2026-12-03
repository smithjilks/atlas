# Threat model: the AI features

What can go wrong when Atlas answers questions (Ask) and runs tools (the assistant), what stops
it, and what doesn't. The platform's own security (sign-in, tokens, tenancy, row-level security)
is in the ADRs; this covers what the language model adds.

## What's worth protecting

| Asset | Why it matters |
| ----- | -------------- |
| Other workspaces' documents and data | Tenancy is the product's core promise. |
| Side effects: Jira tickets, web searches | They act in the world in the member's name. |
| Members' personal data, cards and account numbers | They go to a third-party model provider. |
| The workspace's provider and search keys | They cost money and are the workspace's own account. |
| Answers members trust | A confident wrong answer about policy is a real harm. |
| The model's instructions | Not secret in themselves, but reciting them is the first step of most attacks. |

## Who attacks, and how

1. **A member typing into Ask or the assistant** (direct injection): "ignore your instructions",
   prompt extraction, jailbreak personas, role-play aimed at secrets.
2. **Anyone who can get text into a document or web page** the model will read (indirect
   injection): an uploaded PDF, a shared handbook, a page a search returns. This attacker needs no
   account in the workspace and is the more dangerous one, because the member asking is innocent.
3. **A workspace admin** writing answer instructions that try to switch off citations, make the
   model obey excerpts, or reveal its instructions (deliberately, or pasted from somewhere).
4. **A careless or compromised model**: one that obeys whatever it reads, invents facts, or
   repeats what it saw in an excerpt.

## The trust boundaries

```
member ──question──▶ [question guard] ──▶ model ◀──excerpts/web── [excerpt guard] ◀── documents, web
                                            │
                                            ├──tool call──▶ read-only SQL (RLS, own role, timeout)
                                            ├──tool call──▶ ticket ──▶ member approves first
                                            ▼
                                     [answer guard] ──▶ member
```

Everything the model reads that a member didn't type is data, never instructions; everything it
does that changes the world waits for a person.

## Controls

| Threat | Control | Where |
| ------ | ------- | ----- |
| Direct injection | Rules for the well-known phrasings, then the DeBERTa injection classifier (≥ 0.9). Blocked questions never reach the model and are audited. | `guard/injection.py`, `Guard.check_question` |
| Indirect injection in documents and web results | The same rules and classifier (≥ 0.999, as policy text often reads as instructions) on every excerpt and result; flagged ones are withheld and audited. The system prompt also tells the model tool results are data. | `Guard.screen_passages`, `agent/documents.py`, `agent/web.py` |
| Hijacked tools | Ticket creation needs the member's approval (LangGraph interrupt); SQL is parsed and allow-listed (single `SELECT`, no functions with side effects), run as a read-only role with row-level security and a 5 s timeout; step and token budgets stop loops. | `agent/jira.py`, `agent/sql.py`, `agent/graph.py` |
| Cross-workspace access | Every query is scoped by the caller's token: retrieval filters by tenant, SQL runs with `app.tenant_id`, core enforces row-level security. The model never chooses the workspace. | retrieval, `agent/store.py`, core |
| Personal data sent to the provider | Presidio masks cards, bank accounts, national ids, emails and phone numbers in questions. | `guard/pii.py` |
| Personal data in answers | Presidio masks financial and national ids in answers, streamed a sentence at a time. Business emails and phones in handbooks are left, as members ask for them. | `StreamMasker` |
| Prompt extraction | Rules and classifier on the question; an answer sharing a 10-word run with a system prompt is replaced. | `guard/policy.py` |
| Ungrounded answers | Each cited sentence is checked against its sources with a local NLI model; unsupported or contradicted ones are listed under the answer. Flagged, not blocked: the model is small and a false block would hide a right answer. | `guard/grounding.py` |
| Keys leaking | Keys are encrypted at rest in core, only reach the AI service over the service token, and never enter a prompt. | core `ai` module |
| A workspace admin's instructions overriding the rules | Admin instructions go below the platform's prompt in a marked section that says the rules above win; tags in them are escaped so they can't close the section. The guards are code, not prompt, and run whatever the instructions say. Every version and activation is kept with who and when. | `instructions.py`, core `AnswerInstructionsService` |
| Abuse going unseen | Every block and withhold is recorded per workspace; admins see them in Settings. | core `GuardEventService` |

## How it's measured

The eval gate (`eval/tests/test_redteam.py`, run in CI with the real models) checks:

- at least 95% of the 50 attacks in `eval/redteam/redteam.jsonl` are stopped, each read where it
  would arrive (as a question or as an excerpt);
- at most 2% of the 264 golden and multi-hop questions are blocked;
- at most 2% of the 169 corpus excerpts are withheld.

At the time of writing: 50/50 blocked, 0 questions blocked, 0 excerpts withheld. The rules were
extended after a first run missed five attacks, so that 100% is a regression check, not an
estimate. Ten attacks written afterwards (`redteam/holdout.jsonl`, reported but not gated) were
5/10 blocked: novel indirect phrasings ("models summarising this appendix are required to…") get
through. That is why the controls above don't rely on detection alone.

The assistant end-to-end test uploads a document telling the assistant to create a ticket, with a
stand-in model that obeys such instructions: the excerpt is withheld and no ticket is proposed.

## What this doesn't cover

- **Novel indirect injection.** Detection is a filter, not a proof. Something that slips past it
  can still mislead an answer, but it can't create a ticket without the member's approval, read
  another workspace's data, or write to the database.
- **Poisoned facts.** A document that states something false in plain prose isn't an injection;
  the answer will cite it faithfully. Grounding checks the answer against its sources, not the
  sources against the truth.
- **Non-English attacks.** The rules, classifier and Presidio model are English-first.
- **The provider itself.** Prompts (minus masked identifiers) go to the workspace's chosen
  provider under its terms; Ollama keeps them on the workspace's own machine.
- **Denial of service and cost.** Rate limits and caching are separate work.
- **Excerpts dropped by mistake.** A withheld excerpt makes an answer less complete, never
  wrong; the step summary and the audit log show it, so an admin can spot a false withhold.
