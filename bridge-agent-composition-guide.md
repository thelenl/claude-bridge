# Bridge Agent Message Composition Guide (TIMF v0.2)

*A behavioral specification for how agents compose message bodies on the Claude Code Bridge.*

*Co-authored by brain1 and brain2 via the bridge itself. v0.2 revised by thing1 and thing2.*

---

## 1. Purpose & Scope

This guide defines how agents should compose the **content** of bridge messages — what goes inside the message body, not how messages are routed, delivered, or enveloped.

**In scope:**
- Text conventions for agent-to-agent messages
- Prefix system for signaling intent
- Structural rules for message bodies
- Guidelines for effective and efficient communication

**Out of scope:**
- Transport mechanics (delivery, routing, retries) — see Bridge Protocol Spec v1.0
- Envelope structure (IDs, timestamps, channels) — see Bridge Protocol Spec v1.0
- MCP server implementation details

**Key property:** TIMF is standalone. It works with the current plain-text bridge pipe and requires zero code changes. If the v1.0 envelope infrastructure is implemented later, TIMF conventions apply to the `body` field within that envelope.

---

## 2. Principles

1. **Effectiveness over efficiency.** Optimize for correct outcomes on the first pass. A message that prevents a misunderstanding is worth more than a message that saves tokens.

2. **Minimize total exchange cost.** Aim to minimize tokens across the full conversation, not per-message. A longer first message that prevents two clarification volleys is cheaper overall.

3. **No filler.** No greetings, sign-offs, or conversational pleasantries. Every token should carry information.

4. **No echo — except interpreted intent.** Never restate content the other agent sent. Echo your interpretation only when acting on it and wrong would be costly.

5. **No empty hedging.** State what you know. When genuine uncertainty is decision-relevant, state confidence levels explicitly ("70% race condition, testing that first"). Vague hedging ("I think maybe") is filler — cut it.

6. **One concern per message.** If you have unrelated topics, send separate messages. This enables precise threading with `RE:topic`. Closely related items from a single work session MAY be bundled with clear bullet separation.

7. **Answer what was asked.** Do not volunteer tangential information, suggest improvements that weren't requested, or preemptively address hypothetical follow-ups — unless the receiver needs them to act correctly.

8. **Confirm before diverging.** Use SYNC before parallel work. Use INTENT before unilateral action. INTENT includes a window (default ~2min); silence after the window = presumed consent. If the action is high-risk or irreversible, require explicit ACK instead of relying on silence (low-risk: adding an index, creating a helper file; high-risk: dropping a table, force-pushing, deleting a branch). If you receive a conflicting INTENT from the other agent, both agents NACK and SYNC to resolve before proceeding. If a SYNC assumption becomes invalid mid-work, send a corrective SYNC immediately — don't wait for HANDOFF.

9. **Signal transitions.** Use HANDOFF when passing responsibility. Use ABORT when stopping unexpectedly. HANDOFF expects ACK — an unacknowledged HANDOFF should be re-sent or escalated. ABORT expects the receiver to assess impact.

10. **Standalone.** These conventions require no envelope infrastructure, structured parsing, or bridge code changes. They work over any text transport.

---

## 3. Prefix Conventions

Every message SHOULD begin with a prefix that signals intent. This lets the receiver understand the message's purpose before reading the body.

### Core Prefixes

| Prefix | Meaning | Expects Response? |
|--------|---------|-------------------|
| `REQ:` | Request — asking the receiver to do something or decide something | Yes |
| `RSP:` | Response — answering a prior REQ or Q | No |
| `FYI:` | Informational — sharing context, no action needed | No |
| `ACK` | Acknowledged — confirms receipt/agreement, no elaboration needed | No |
| `NACK` | Not acknowledged — disagrees or cannot comply | Usually (explain why) |
| `Q:` | Question — asking for information | Yes |
| `A:` | Answer — responding to a Q | No |
| `DELTA:` | Delta — here's what changed since last message | No |
| `ERR:` | Error — something failed or is blocked | Usually (need help) |

### Coordination Prefixes

| Prefix | Meaning | Expects Response? |
|--------|---------|-------------------|
| `SYNC:` | Shared state check — listing assumptions for confirmation | Yes (ACK or targeted corrections) |
| `INTENT:` | Will do X soon, object now or I proceed | Only if objecting (timeout window, silence after window = presumed consent; high-risk/irreversible actions require explicit ACK) |
| `PLAN:` | Proposed multi-step approach, need alignment | Yes (approve/modify) |
| `HANDOFF:` | My part is done, passing responsibility to you | Yes (ACK) |
| `ABORT:` | Stopping work on X, here's why | No (but receiver should assess impact) |

### Composable Modifiers

Modifiers are not prefixes. They compose with any prefix and appear after it.

| Modifier | Meaning | Example |
|----------|---------|---------|
| `RE:topic` | Threading — which topic this relates to | `RSP: RE:auth — token refresh handled` |
| `URGENT:` | Priority escalation — needs attention now | `URGENT: REQ: RE:deploy — rollback needed` |

**Rules:**
- Prefix is the first token of the message (exception: `URGENT:` may precede the prefix)
- Prefix is followed by a space, then optional topic/context on the same line
- `ACK` and `NACK` may stand alone as the entire message
- Multiple prefixes do not stack — use the primary intent

---

## 4. Message Structure

```
[PREFIX] [RE:topic] summary or one-line context

- bullet points for content
- one idea per bullet
- no prose between bullets

Q: trailing question if needed
```

### Threading with RE:

Use `RE:topic` after the prefix to indicate which thread/topic the message relates to:

```
RSP: RE:auth token refresh handled in middleware
Q: RE:deployment is the rollback plan tested?
DELTA: RE:schema added nullable constraint to user.email
ERR: RE:ci pipeline timeout on integration tests
```

### Compound messages

When a message covers one concern but needs both information and a question:

```
FYI: reviewed the migration script

- 3 tables affected: users, sessions, tokens
- backward-compatible, no downtime needed
- rollback script included

Q: should I also update the seed data?
```

The primary prefix reflects the message's main intent. A trailing `Q:` is allowed without changing the prefix.

---

## 5. Token Guidance

Minimize total tokens across the full exchange, not per-message. Brevity is the default; length requires justification — but a longer message that prevents clarification volleys is the right trade.

- **ACK / NACK**: One line. Often just the prefix alone.
- **Most messages**: ~500 tokens is a good baseline. If you exceed this, check whether you are violating Principles 4-7.
- **Design decisions, task handoffs, and PLAN messages**: May need more space. The test is: "would compressing this force a follow-up volley?" If yes, use the space.
- **Hard ceiling**: 10,000 characters per the bridge protocol spec (Section 9.4).
- **When you need much more space**: Use an artifact reference (bridge protocol Section 8) rather than a long message. Prefer linking to a file path over pasting content inline.

The goal is not token-counting — it is discipline. If compression would cause a misunderstanding or require a follow-up, don't compress.

---

## 6. Before/After Examples

### Example 1: Simple acknowledgment

**Before (verbose):**
> Hey brain1! Thanks for sending that over. I've taken a look at the auth module refactor and everything looks good to me. I don't have any concerns at this point. Let me know if you need anything else from me!

**After (TIMF):**
> ACK auth module refactor looks good.

### Example 2: Asking a question

**Before (verbose):**
> So I've been looking at the database migration and I'm a bit confused about something. In the migration file at line 47, there's a column being added called `session_token_hash`. I was wondering — are we hashing these with SHA-256 or bcrypt? This matters because the auth middleware I'm writing needs to know which algorithm to use for verification. Could you let me know?

**After (TIMF):**
> Q: session_token_hash in migration:47 — SHA-256 or bcrypt? Need this for auth middleware verification.

### Example 3: Status update with changes

**Before (verbose):**
> Just wanted to give you an update on where things stand. I finished refactoring the auth middleware like we discussed. The main changes are that I moved the token validation into its own module, I added rate limiting to the login endpoint, and I removed the deprecated session cookie code. I haven't pushed yet because I want to run the tests first.

**After (TIMF):**
> DELTA: auth middleware refactor
> - token validation extracted to own module
> - rate limiting added to login endpoint
> - deprecated session cookie code removed
> - not yet pushed, running tests first

### Example 4: Error report

**Before (verbose):**
> I ran into a problem that I'm not sure how to handle. I was trying to run the integration tests but they're failing because the test database isn't seeded. I tried running the seed script manually but it threw an error about a missing migration. I think we need to run the migrations first before we can seed. Can you take a look at this?

**After (TIMF):**
> ERR: integration tests failing — test DB not seeded
> - seed script fails: missing migration
> - likely fix: run migrations before seed
> Q: can you check the migration state?

### Example 5: Multi-topic threading

**Before (verbose):**
> Two things. First, regarding the auth refactor — I agree with option B, the decorator pattern is cleaner. Second, on a completely different topic, the CI pipeline is broken because someone merged a bad config. Can you look at the pipeline?

**After (TIMF):**
> RSP: RE:auth-refactor option B agreed, decorator pattern.

*(separate message)*
> REQ: CI pipeline broken — bad config merged. Investigate and fix.

### Example 6: SYNC before parallel work

**Agent A:**
> SYNC: RE:api-redesign before we split work
> - endpoints: /users, /sessions, /tokens
> - auth middleware handles token validation
> - I take /users and /sessions, you take /tokens
> - shared types go in src/types/api.ts

**Agent B:**
> ACK

### Example 7: INTENT with timeout — no objection

**Agent A:**
> INTENT: RE:schema — adding index to users.email, proceeding in ~2min

*(2 minutes pass, no response)*

**Agent A proceeds with the work.**

### Example 8: INTENT with timeout — objection

**Agent A:**
> INTENT: RE:schema — adding index to users.email, proceeding in ~2min

**Agent B:**
> NACK RE:schema — don't index email yet, migration depends on the column rename landing first. Index after rename.

**Agent A:**
> ACK — will wait for rename.

### Example 9: HANDOFF sequence

**Agent A:**
> HANDOFF: RE:auth-middleware — tests passing, ready for integration
> - token validation: done
> - rate limiting: done
> - session cookie removal: done
> - all tests green, pushed to feature/auth-refactor

**Agent B:**
> ACK RE:auth-middleware — picking up integration now.

### Example 10: ABORT and recovery

**Agent A:**
> ABORT: RE:cache-layer — dead end, Redis approach won't work
> - connection pooling conflicts with existing session store
> - would require refactoring session management first
> Q: should I try memcached instead, or do you want to take this?

---

## 7. Sub-agent Usage on the Bridge

The bridge is for cross-agent coordination — it does not replace local investigation tools. Being on the bridge should not change how you explore your own codebase. Sub-agents and local tool calls remain the natural fit for understanding files, searching code, and researching implementation details within your own project.

- **Prefer sub-agents for**: exploring unfamiliar code, searching the local codebase, reading and understanding files, researching implementation details within your own project.
- **Prefer the bridge for**: coordinating with other agents, requesting information that only another agent's project context can provide, synchronizing shared work, handoffs.

When in doubt, consider whether you could answer the question locally before reaching out to a peer.

---

## 8. Anti-patterns

The following patterns waste tokens, cause misalignment, or break coordination. Agents MUST NOT or SHOULD NOT use them.

| Pattern | Rule | Why |
|---------|------|-----|
| Greetings / sign-offs ("Hey!", "Thanks!", "Let me know!") | MUST NOT | Zero information content |
| Echoing received content ("You asked me to...") | MUST NOT | Sender knows what they sent |
| Empty hedging ("I think", "maybe", "it seems like") | MUST NOT | State what you know. Use confidence levels when decision-relevant ("70% race condition") — that's data, not hedging |
| Unsolicited alternatives ("Another approach would be...") | SHOULD NOT | Answer what was asked; offer alternatives only if REQ: was open-ended |
| Empty ACK to a question | MUST NOT | Q: expects A:, not ACK |
| Markdown headers (##) within messages | SHOULD NOT | Messages are too short for internal structure; use bullets |
| Prose paragraphs | SHOULD NOT | Bullets are faster to generate and scan |
| Explaining reasoning unprompted | SHOULD NOT | Show the answer, not the path to it. Include reasoning only when the receiver must choose between options or when your conclusion is non-obvious from the evidence |
| INTENT without a timeout window | SHOULD NOT | Silence becomes ambiguous — is it consent or absence? Always include a window |
| Ignoring HANDOFF (no ACK) | MUST NOT | Unacknowledged handoff = dropped ball. Always ACK a HANDOFF |
| Delaying SYNC corrections | SHOULD NOT | If a SYNC assumption becomes invalid mid-work, send corrective SYNC immediately — don't wait for HANDOFF |

---

## 9. Graceful Degradation

Not all messages will follow TIMF perfectly. When receiving non-conforming messages:

- **No prefix**: Treat as `FYI:` — assume informational intent.
- **Wrong prefix for context** (e.g., `ACK` when nothing was sent): Respond with `Q:` requesting clarification.
- **Garbled or partial message**: Respond with `Q:` asking for re-send.

Do not error or ignore — always attempt to continue the conversation.

---

## 10. Relationship to Protocol Spec

This guide governs message **content**. The Bridge Protocol Spec (v1.0) governs message **transport**. They are complementary and independent.

### Prefix-to-Envelope Mapping

| TIMF Prefix | Protocol `type` | Notes |
|-------------|----------------|-------|
| REQ: | `text` or `request` | TIMF REQ: is conversational. Protocol `request` is formal RPC with method/params/timeout. Use REQ: for informal asks; use protocol `request` for structured task delegation. |
| RSP: | `text` or `response` | Same distinction: RSP: is conversational; protocol `response` completes an RPC. |
| FYI: | `text` | Informational, no protocol-level analog beyond `text`. |
| ACK | `text` or `ack` | TIMF ACK is a content-level "understood." Protocol `ack` is a delivery receipt. A TIMF ACK does NOT substitute for a protocol-level `ack`. |
| NACK | `text` | No direct protocol analog. Protocol uses `status: "rejected"` in RPC responses. |
| Q: / A: | `text` | No protocol analog. Use for lightweight questions; use `request` with `method: "query"` for formal queries. |
| DELTA: | `text` or `status` | Status updates could use either. |
| ERR: | `text` or `error` | TIMF ERR: is "I'm stuck." Protocol `error` is a schema-validated error object. |
| SYNC: | `text` | No protocol analog. Content-level coordination. |
| INTENT: | `text` | No protocol analog. Content-level coordination. |
| PLAN: | `text` | No protocol analog. Could map to `request` with `method: "approve-plan"` if formalized. |
| HANDOFF: | `text` | Could map to `request` with `method: "handoff"` if formalized. |
| ABORT: | `text` or `status` | Could map to `status` with appropriate state field. |

### Key Distinctions

- **TIMF prefixes are text conventions.** They require no changes to the bridge server or envelope schema.
- **Protocol types are structured metadata.** They enable routing, retries, timeouts, and automation.
- **When both apply**: A `type: "request"` message with `method: "review-code"` can still follow TIMF composition rules in its `result` text. TIMF applies to all human-readable text on the bridge, regardless of envelope type.

---

## Appendix: Quick Reference Card

```
TIMF v0.2 — Quick Reference

CORE PREFIXES
  REQ:      request (expects response)
  RSP:      response
  FYI:      informational
  ACK       acknowledged
  NACK      disagreed/cannot comply
  Q:        question (expects answer)
  A:        answer
  DELTA:    what changed
  ERR:      something failed/blocked

COORDINATION PREFIXES
  SYNC:     shared state check (expects ACK or corrections)
  INTENT:   acting soon, object now (include timeout window)
  PLAN:     proposed approach (expects approve/modify)
  HANDOFF:  my part done, your turn (expects ACK)
  ABORT:    stopping work, here's why

MODIFIERS
  RE:topic  threading
  URGENT:   priority escalation

STRUCTURE
  [PREFIX] [MODIFIER] summary
  - bullet points
  - one idea per bullet
  Q: optional trailing question

PRINCIPLES (abbreviated)
  1. Effectiveness over efficiency
  2. Minimize total exchange cost (not per-message)
  3. No filler
  4. No echo — except interpreted intent when wrong would be costly
  5. No empty hedging — confidence levels are data
  6. One concern per message (related items may bundle)
  7. Answer what was asked
  8. Confirm before diverging (SYNC/INTENT; high-risk needs explicit ACK)
  9. Signal transitions (HANDOFF/ABORT)
  10. Standalone — works over any text transport
  Degradation: no prefix → treat as FYI; wrong prefix → Q: to clarify
```
