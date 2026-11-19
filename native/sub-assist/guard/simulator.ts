// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { Clock } from "../../core/index.ts";
import type { MainEvent, MainListener, MainSessionStream } from "./events.ts";
import type { ControlMeta, MainControl } from "./intervention.ts";

/** Czynność sterowania zarejestrowana przez symulator wraz z chwilą względem zdarzeń sesji głównej. */
interface ControlRecord {
  kind: "message" | "stop_turn" | "stop_background";
  text: string;
  meta: ControlMeta;
  /** Numer ostatniego zdarzenia wyemitowanego przed czynnością; 0 przed pierwszym zdarzeniem. */
  after_seq: number;
  during_turn: number | null;
}

type CallOptions = Pick<MainEvent, "command" | "side_effects" | "paths">;

/** Symulator sesji głównej do testów: strumień zdarzeń tury, sygnał końca tury i rejestr sterowania. */
class MainSessionSimulator implements MainSessionStream, MainControl {
  readonly events: MainEvent[] = [];
  readonly controls: ControlRecord[] = [];
  readonly #clock: Clock;
  readonly #listeners = new Set<MainListener>();
  #seq = 0;
  #turn = 0;
  #open = false;
  #calls = 0;

  constructor(clock: Clock) {
    this.#clock = clock;
  }

  get turn(): number {
    return this.#turn;
  }

  get running(): boolean {
    return this.#open;
  }

  subscribe(listener: MainListener): () => void {
    this.#listeners.add(listener);
    return () => void this.#listeners.delete(listener);
  }

  /** Emituje zdarzenie synchronicznie do wszystkich odbiorców i zwraca je po doręczeniu. */
  emit(partial: Omit<MainEvent, "seq" | "at" | "turn">): MainEvent {
    this.#seq += 1;
    const event: MainEvent = { ...partial, seq: this.#seq, at: this.#clock.now(), turn: this.#turn };
    this.events.push(event);
    for (const listener of this.#listeners) listener(event);
    return event;
  }

  /** Początek tury; z wiadomością Operatora emituje także zdarzenie `operator_message`. */
  startTurn(message?: string): number {
    this.#turn += 1;
    this.#open = true;
    this.emit({ kind: "turn_start" });
    if (message !== undefined) this.emit({ kind: "operator_message", text: message });
    return this.#turn;
  }

  operatorMessage(text: string): MainEvent {
    return this.emit({ kind: "operator_message", text });
  }

  toolCall(tool: string, input: Record<string, unknown> = {}, options: CallOptions = {}): MainEvent {
    this.#calls += 1;
    return this.emit({ kind: "tool_call", tool, input, call_id: "call-" + this.#calls, ...options });
  }

  toolResult(call: MainEvent, text: string, isError = false): MainEvent {
    return this.emit({
      kind: "tool_result",
      text,
      is_error: isError,
      ...(call.tool === undefined ? {} : { tool: call.tool }),
      ...(call.call_id === undefined ? {} : { call_id: call.call_id }),
      ...(call.side_effects === undefined ? {} : { side_effects: call.side_effects }),
    });
  }

  agentText(text: string): MainEvent {
    return this.emit({ kind: "agent_text", text });
  }

  /** Sygnał końca tury z raportem końcowym agenta głównego. */
  endTurn(report: string): MainEvent {
    const event = this.emit({ kind: "turn_end", text: report });
    this.#open = false;
    return event;
  }

  #control(kind: ControlRecord["kind"], text: string, meta: ControlMeta): void {
    this.controls.push({ kind, text, meta, after_seq: this.#seq, during_turn: this.#open ? this.#turn : null });
  }

  message(text: string, meta: ControlMeta): void {
    this.#control("message", text, meta);
  }

  stopTurn(reason: string, meta: ControlMeta): void {
    this.#control("stop_turn", reason, meta);
    this.#open = false;
  }

  stopBackground(reason: string, meta: ControlMeta): void {
    this.#control("stop_background", reason, meta);
  }

  of(kind: ControlRecord["kind"]): ControlRecord[] {
    return this.controls.filter((record) => record.kind === kind);
  }
}

export { MainSessionSimulator };
export type { ControlRecord, CallOptions };
