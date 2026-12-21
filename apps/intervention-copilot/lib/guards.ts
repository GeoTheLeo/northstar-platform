// Guardrails for the agent's tools (OWASP LLM06 excessive agency, LLM02,
// LLM05, LLM10). Enforced in code, not just asked for in the prompt: the
// model can be talked out of a prompt rule, never out of a thrown error.
// Pure functions with no local imports, so lib/guards.test.ts can run
// them directly under `node --test`.

// Blast radius of one run: a request to "queue everyone" stops here; more
// proposals take another deliberate run.
export const MAX_PROPOSALS_PER_RUN = 5;

// Tool calls one run may make before tools refuse and the model must
// summarise (runaway loops cost money and hammer the model API).
export const MAX_TOOL_CALLS_PER_RUN = 25;

// Model turns per run (SDK tool runner max_iterations).
export const MAX_AGENT_ITERATIONS = 15;

// Characters per chat message accepted by /api/agent.
export const MAX_MESSAGE_CHARS = 4000;

export const MAX_DRAFT_CHARS = 1500;

const URL_PATTERN = /\b(?:https?:\/\/|www\.)\S+/i;
const EMAIL_PATTERN = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/;
const PHONE_PATTERN = /\+\d{1,3}[\s\-/]?\(?\d{1,4}\)?(?:[\s\-/]?\d{2,5}){2,4}|\b0\d{2,4}[\s/-]\d{5,9}\b/;
const STUDENT_REF = /\bstudent\s*(?:#|id\s*|number\s*)?(\d+)/gi;

// Problems with a draft (or rationale) that would go to a student once a
// human approves it. Empty list: acceptable.
export function draftProblems(text: string, studentId: number): string[] {
  const problems: string[] = [];

  if (text.length > MAX_DRAFT_CHARS) {
    problems.push(`longer than ${MAX_DRAFT_CHARS} characters`);
  }
  if (URL_PATTERN.test(text)) {
    problems.push("contains a link (links are added by staff, never by the agent)");
  }
  if (EMAIL_PATTERN.test(text)) {
    problems.push("contains an email address");
  }
  if (PHONE_PATTERN.test(text)) {
    problems.push("contains a phone number");
  }

  const others = [...text.matchAll(STUDENT_REF)]
    .map((m) => Number(m[1]))
    .filter((id) => id !== studentId);

  if (others.length) {
    problems.push(`mentions another student (${[...new Set(others)].join(", ")})`);
  }

  return problems;
}

// Per-run counters, created fresh for every agent run.
export function createRunBudget() {
  let toolCalls = 0;
  let proposals = 0;

  return {
    // Throws once the run has used its tool-call budget.
    spendToolCall(): void {
      toolCalls += 1;
      if (toolCalls > MAX_TOOL_CALLS_PER_RUN) {
        throw new Error(
          `Tool budget exhausted (${MAX_TOOL_CALLS_PER_RUN} calls per run). Stop calling tools and summarise what you have.`,
        );
      }
    },

    // Returns a refusal reason once the run has queued its maximum.
    proposalLimitReason(): string | null {
      return proposals >= MAX_PROPOSALS_PER_RUN
        ? `Limit reached: at most ${MAX_PROPOSALS_PER_RUN} proposals per run. Tell the user to review these first and start a new request for more.`
        : null;
    },

    recordProposal(): void {
      proposals += 1;
    },
  };
}

export type RunBudget = ReturnType<typeof createRunBudget>;
