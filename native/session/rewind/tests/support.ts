// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { defineTool } from "../../../core/index.ts";
import type { EnvSource } from "../../../core/index.ts";
import { tools as checkpointTools } from "../../checkpoint/index.ts";
import { createWorkspaceHarness } from "../../checkpoint/tests/support.ts";
import type { WorkspaceHarness } from "../../checkpoint/tests/support.ts";
import { tools as rewindTools } from "../index.ts";
import type { ConversationControl, ConversationTurn } from "../index.ts";

/** Zadanie próbne trwające do zatrzymania. */
const probe = defineTool<Record<string, never>>({
  name: "SessionProbe",
  description: "Zadanie próbne trwające do zatrzymania.",
  sideEffects: "read",
  inputSchema: { type: "object", properties: {}, additionalProperties: false },
  async run(_input, context) {
    await new Promise<void>((resolve) => context.signal.addEventListener("abort", () => resolve()));
    return { text: "zatrzymane" };
  },
});

/** Symulacja rozmowy Code CLI: tury, odcięte części i wiadomości przekazane do wykonania. */
class FakeConversation implements ConversationControl {
  log: ConversationTurn[] = [];
  readonly branches = new Map<string, ConversationTurn[]>();
  readonly stops: string[] = [];
  readonly injected: string[] = [];
  readonly #now: () => number;

  constructor(now: () => number) {
    this.#now = now;
  }

  turns(): readonly ConversationTurn[] {
    return this.log;
  }

  async stop(reason: string): Promise<void> {
    this.stops.push(reason);
  }

  #keep(turns: ConversationTurn[]): string {
    const id = "branch-" + String(this.branches.size + 1);
    this.branches.set(id, turns);
    return id;
  }

  async truncate(turn: number): Promise<{ branch: string | null; removed: number }> {
    const cut = this.log.filter((item) => item.number >= turn);
    this.log = this.log.filter((item) => item.number < turn);
    return { branch: this.#keep(cut), removed: cut.length };
  }

  async inject(message: string): Promise<void> {
    this.injected.push(message);
    this.log.push({ number: this.log.length + 1, message, startedAt: this.#now(), endedAt: null });
  }

  async restore(branch: string): Promise<{ restored: boolean; branch: string | null }> {
    const tail = this.branches.get(branch);
    const first = tail?.[0]?.number;
    if (tail === undefined || first === undefined) return { restored: false, branch: null };
    const replaced = this.log.filter((item) => item.number >= first);
    this.log = [...this.log.filter((item) => item.number < first), ...tail];
    return { restored: true, branch: this.#keep(replaced) };
  }
}

interface RewindHarness extends WorkspaceHarness {
  conversation: FakeConversation;
  /** Wykonuje turę: nowa wiadomość Operatora albo tura już otwarta, zmiany plików, punkt automatyczny. */
  turn(message: string | null, edit: () => void): Promise<number>;
}

function createRewindHarness(options: { env?: EnvSource; connected?: boolean } = {}): RewindHarness {
  let now = (): number => 0;
  const conversation = new FakeConversation(() => now());
  const services = options.connected === false ? {} : { conversation };
  const harness = createWorkspaceHarness({ toolset: [...checkpointTools, ...rewindTools, probe], services, ...(options.env === undefined ? {} : { env: options.env }) });
  now = () => harness.clock.now();
  return {
    ...harness,
    conversation,
    turn: async (message, edit) => {
      harness.clock.advance(1000);
      if (message !== null) conversation.log.push({ number: conversation.log.length + 1, message, startedAt: harness.clock.now(), endedAt: null });
      const turn = conversation.log.at(-1) as ConversationTurn;
      edit();
      turn.endedAt = harness.clock.now();
      await harness.operator("SessionCheckpoint", { action: "create", automatic: true, turn: turn.number });
      return turn.number;
    },
  };
}

export { FakeConversation, createRewindHarness, probe };
export type { RewindHarness };
