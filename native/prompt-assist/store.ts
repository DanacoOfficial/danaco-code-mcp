// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { ToolError } from "../core/index.ts";
import type { Clock, SessionAccess } from "../core/index.ts";
import { AREA } from "./settings.ts";

type ProposalState = "drafting" | "waiting_operator" | "ready" | "sent" | "rejected" | "failed";
type Author = "assistant" | "operator";
type Target = "queue" | "main";
type MessageKind = "content" | "remarks" | "edit" | "answer" | "reply" | "decision";

interface Version {
  number: number;
  content: string;
  author: Author;
  /** Poprawki wątpliwe oznaczone przez asystenta do potwierdzenia. */
  confirmations: string[];
  created_at: number;
  path: string;
}

interface Dispatch {
  target: Target;
  version: number;
  at: number;
  queue_id: string | null;
  queue_number: number | null;
  path: string;
}

interface Proposal {
  id: string;
  state: ProposalState;
  /** Dosłowna treść zgłoszona przez Operatora. */
  source: string;
  versions: Version[];
  created_at: number;
  updated_at: number;
  error: string | null;
  dispatch: Dispatch | null;
  reject_reason: string | null;
  /** PID procesu prowadzącego bieżącą turę redakcji. */
  host?: number;
}

interface Question {
  id: string;
  proposal_id: string;
  text: string;
  options: string[];
  answer: string | null;
  asked_at: number;
  answered_at: number | null;
}

interface SideMessage {
  role: Author;
  kind: MessageKind;
  proposal_id: string;
  text: string;
  at: number;
}

interface WindowState {
  open: boolean;
  opened_at: number | null;
  closed_at: number | null;
}

interface AssistState {
  version: 1;
  window: WindowState;
  counters: { proposal: number; question: number };
  messages: SideMessage[];
  proposals: Proposal[];
  questions: Question[];
}

type EventType =
  | "window_opened"
  | "window_closed"
  | "operator_message"
  | "assistant_started"
  | "assistant_chunk"
  | "assistant_message"
  | "tool_call"
  | "tool_result"
  | "proposal"
  | "proposal_state"
  | "question"
  | "question_answered"
  | "dispatch"
  | "error";

/** Zdarzenie kontraktu okna bocznego; `seq` rośnie o jeden w obrębie sesji. */
interface WindowEvent {
  seq: number;
  at: number;
  type: EventType;
  proposal_id: string | null;
  work_id: string;
  data: Record<string, unknown>;
}

interface WindowSink {
  push(event: WindowEvent): void;
}

const STATE_FILE = "state.json";
const EVENTS_FILE = "events.jsonl";
const INTERRUPTED = "Redakcja została przerwana przed otrzymaniem odpowiedzi asystenta.";

/** Numery ostatnich zdarzeń i trwające tury w tym procesie; klucz zaczyna się od katalogu sesji. */
const sequences = new Map<string, number>();
const activeTurns = new Set<string>();

function emptyState(): AssistState {
  return { version: 1, window: { open: false, opened_at: null, closed_at: null }, counters: { proposal: 0, question: 0 }, messages: [], proposals: [], questions: [] };
}

function lineCount(path: string): number {
  if (!existsSync(path)) return 0;
  return readFileSync(path, "utf8").split("\n").filter((line) => line !== "").length;
}

/** Trwały stan asystenta jednej sesji; każda zmiana jest synchronicznym odczytem i zapisem atomowym. */
class AssistStore {
  readonly #session: SessionAccess;
  readonly #clock: Clock;
  readonly #statePath: string;
  readonly #eventsPath: string;
  sink: WindowSink | null = null;

  constructor(session: SessionAccess, clock: Clock) {
    this.#session = session;
    this.#clock = clock;
    session.area(AREA);
    this.#statePath = session.path(AREA, STATE_FILE);
    this.#eventsPath = session.path(AREA, EVENTS_FILE);
  }

  get eventsPath(): string {
    return this.#eventsPath;
  }

  now(): number {
    return this.#clock.now();
  }

  read(): AssistState {
    if (!existsSync(this.#statePath)) return emptyState();
    try {
      const parsed = JSON.parse(readFileSync(this.#statePath, "utf8")) as AssistState;
      if (parsed.version !== 1 || !Array.isArray(parsed.proposals)) throw new Error("wersja");
      return parsed;
    } catch {
      throw new ToolError("state_corrupt", "Plik stanu asystenta jest uszkodzony: " + this.#statePath + ".", "Przenieś plik w inne miejsce, aby rozpocząć od stanu pustego.");
    }
  }

  update<T>(change: (state: AssistState) => T): T {
    const state = this.read();
    const outcome = change(state);
    this.#session.write(AREA + "/" + STATE_FILE, JSON.stringify(state, null, 1) + "\n");
    return outcome;
  }

  /** Zapisuje tekst w obszarze programu i zwraca ścieżkę bezwzględną. */
  file(relative: string, text: string): string {
    return this.#session.write(AREA + "/" + relative, text);
  }

  event(type: EventType, workId: string, proposalId: string | null, data: Record<string, unknown> = {}): WindowEvent {
    const seq = (sequences.get(this.#eventsPath) ?? lineCount(this.#eventsPath)) + 1;
    sequences.set(this.#eventsPath, seq);
    const event: WindowEvent = { seq, at: this.now(), type, proposal_id: proposalId, work_id: workId, data };
    appendFileSync(this.#eventsPath, JSON.stringify(event) + "\n");
    try {
      this.sink?.push(event);
    } catch {
      this.sink = null;
    }
    return event;
  }

  events(after = 0): WindowEvent[] {
    if (!existsSync(this.#eventsPath)) return [];
    const rows = readFileSync(this.#eventsPath, "utf8").split("\n").filter((line) => line !== "");
    return rows.map((line) => JSON.parse(line) as WindowEvent).filter((event) => event.seq > after);
  }

  #turnKey(proposalId: string): string {
    return this.#statePath + "#" + proposalId;
  }

  beginTurn(proposalId: string): void {
    activeTurns.add(this.#turnKey(proposalId));
  }

  /** Czy turę propozycji prowadzi ten proces albo inny działający proces. */
  #hosted(proposal: Proposal): boolean {
    if (activeTurns.has(this.#turnKey(proposal.id))) return true;
    if (proposal.host === undefined || proposal.host === process.pid) return false;
    try {
      process.kill(proposal.host, 0);
      return true;
    } catch {
      return false;
    }
  }

  endTurn(proposalId: string): void {
    activeTurns.delete(this.#turnKey(proposalId));
  }

  isActive(proposalId: string): boolean {
    return activeTurns.has(this.#turnKey(proposalId));
  }

  /** Propozycje w redakcji bez działającego procesu tury (po restarcie) przechodzą do stanu `failed`; treść zostaje. */
  recover(): string[] {
    const lost = this.read().proposals.filter((proposal) => proposal.state === "drafting" && !this.#hosted(proposal));
    if (lost.length === 0) return [];
    const ids = lost.map((proposal) => proposal.id);
    this.update((state) => {
      for (const proposal of state.proposals) {
        if (!ids.includes(proposal.id)) continue;
        proposal.state = "failed";
        proposal.error = INTERRUPTED;
        proposal.updated_at = this.now();
      }
    });
    return ids;
  }
}

function findProposal(state: AssistState, id: string): Proposal {
  const found = state.proposals.find((proposal) => proposal.id === id);
  if (found === undefined) throw new ToolError("not_found", "Nie ma propozycji " + id + ".", "Wykaz propozycji zwraca polecenie list.");
  return found;
}

function latestVersion(proposal: Proposal): Version | null {
  return proposal.versions[proposal.versions.length - 1] ?? null;
}

function openQuestions(state: AssistState, proposalId: string): Question[] {
  return state.questions.filter((question) => question.proposal_id === proposalId && question.answer === null);
}

export { STATE_FILE, EVENTS_FILE, INTERRUPTED, AssistStore, emptyState, findProposal, latestVersion, openQuestions };
export type { ProposalState, Author, Target, MessageKind, Version, Dispatch, Proposal, Question, SideMessage, WindowState, AssistState, EventType, WindowEvent, WindowSink };
