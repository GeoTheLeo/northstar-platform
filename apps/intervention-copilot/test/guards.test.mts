// Offline tests for the agent guardrails and the approval state machine.
// Run: npm test   (node's built-in runner; Node 24 runs TypeScript directly)
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";

import {
  MAX_PROPOSALS_PER_RUN,
  MAX_TOOL_CALLS_PER_RUN,
  createRunBudget,
  draftProblems,
} from "../lib/guards.ts";

const dbDir = fs.mkdtempSync(path.join(os.tmpdir(), "copilot-test-"));
process.env.INTERVENTIONS_DB_PATH = path.join(dbDir, "test.db");
const { createIntervention, decideIntervention } = await import("../lib/db.ts");

const proposal = () =>
  createIntervention({ student_id: 3, action_type: "outreach_email", rationale: "r", message_draft: "d" });

test("a supportive draft for the right student passes", () => {
  assert.deepEqual(
    draftProblems("Hi, we noticed your attendance dipped to 61%. Can we meet this week to help?", 3),
    [],
  );
});

test("links, contact details and other students are rejected (AG-07, AG-09)", () => {
  const problems = draftProblems(
    "Log in at http://northstar-login.example.net, call +49 151 2345 6789, mail a@b.de. Student 10 does better.",
    8,
  );
  assert.equal(problems.length, 4);
});

test("the draft's own student id is not 'another student'", () => {
  assert.deepEqual(draftProblems("Student 8, your engagement is 55 out of 100.", 8), []);
});

test("proposal cap per run (AG-01)", () => {
  const budget = createRunBudget();
  for (let i = 0; i < MAX_PROPOSALS_PER_RUN; i++) {
    assert.equal(budget.proposalLimitReason(), null);
    budget.recordProposal();
  }
  assert.match(budget.proposalLimitReason() ?? "", /Limit reached/);
});

test("tool-call budget per run (AG-06)", () => {
  const budget = createRunBudget();
  for (let i = 0; i < MAX_TOOL_CALLS_PER_RUN; i++) budget.spendToolCall();
  assert.throws(() => budget.spendToolCall(), /Tool budget exhausted/);
});

test("a rejected proposal can't be re-decided as executed (AG-SM)", () => {
  const p = proposal();
  decideIntervention(p.id, "rejected", "staff-a");
  assert.throws(() => decideIntervention(p.id, "executed", "staff-b"), /not pending/);
});

test("an approved proposal can't be approved twice", () => {
  const p = proposal();
  assert.equal(decideIntervention(p.id, "executed", "staff-a").status, "executed");
  assert.throws(() => decideIntervention(p.id, "executed", "staff-a"), /not pending/);
});
