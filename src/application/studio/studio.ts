import type { Account } from "@/domain/account/account";
import { isStudioId } from "@/domain/studio/slice";
import { isRole } from "@/domain/studio/roleVoice";
import type { CommandOutcome, QgWorkspace, StudioCommand, TakeAudio } from "./ports";
import { checkStudio, type StudioGate } from "./studioGate";
import {
  parseStudioView,
  type StudioFormatProblem,
  type StudioSetView,
} from "./studioView";

type Denied = Exclude<StudioGate, { ok: true }>;

/** 一套題組（或完整考卷）的審題畫面資料 */
export class GetStudioSet {
  constructor(private readonly workspace: QgWorkspace | null) {}

  async execute(input: {
    actor: Account | null;
    id: string;
  }): Promise<
    | Denied
    | { ok: true; view: StudioSetView }
    | { ok: true; view: null; problems: StudioFormatProblem[] }
    | { ok: false; reason: "noSuchSet" }
  > {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok) return gate;
    if (!isStudioId(input.id)) return { ok: false, reason: "noSuchSet" };
    const raw = await gate.workspace.view(input.id);
    if (raw === null) return { ok: false, reason: "noSuchSet" };
    const parsed = parseStudioView(raw);
    if (!parsed.ok) return { ok: true, view: null, problems: parsed.problems };
    const exams =
      parsed.view.kind === "set" ? await gate.workspace.examsUsing(input.id) : [];
    return { ok: true, view: { ...parsed.view, exams } };
  }
}

export type CommandResult =
  /** exams：打包題組時一起重組好的完整考卷（#372） */
  | { ok: true; output: string; exams: string[] }
  | { ok: false; reason: "denied" | "badRequest" | "busy" }
  /** exam：卡在重組哪一份完整考卷；題組本身就沒打包成功時是 null */
  | { ok: false; reason: "failed"; output: string; exam: string | null };

/**
 * 重錄、選版、打包、聽錄音作答、試聽聲音、整個角色換聲音（#327）：交給出題工具做。
 * 打包題組時，用到它的完整考卷接著照原編號重組（#372）：題組打包成功才重組，依序一份一份來，任一份失敗就停下回報。
 * 同一套題組（或要一起重組的完整考卷）已經有工作室發起的指令在跑時，再按會被擋下（不會同時跑兩個）。
 */
export class RunStudioCommand {
  private readonly busy = new Set<string>();

  constructor(private readonly workspace: QgWorkspace | null) {}

  async execute(input: {
    actor: Account | null;
    command: StudioCommand;
  }): Promise<CommandResult> {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok) return { ok: false, reason: "denied" };
    const c = input.command;
    if (!isStudioId(c.id) || !validCommand(c)) return { ok: false, reason: "badRequest" };
    const ws = gate.workspace;
    const exams =
      c.kind === "bundle" ? (await ws.examsUsing(c.id)).filter(isStudioId) : [];
    const ids = [c.id, ...exams];
    if (ids.some((id) => this.busy.has(id))) return { ok: false, reason: "busy" };
    ids.forEach((id) => this.busy.add(id));
    try {
      const out: CommandOutcome = await ws.run(c);
      if (!out.ok) return { ok: false, reason: "failed", output: out.output, exam: null };
      const outputs = [out.output];
      for (const exam of exams) {
        const r = await ws.run({ kind: "bundle", id: exam });
        if (!r.ok) return { ok: false, reason: "failed", output: r.output, exam };
        outputs.push(r.output);
      }
      return { ok: true, output: outputs.join("\n\n"), exams };
    } finally {
      ids.forEach((id) => this.busy.delete(id));
    }
  }

  /** 這一套現在有沒有指令在跑（畫面一進來就看得出來） */
  isBusy(id: string): boolean {
    return this.busy.has(id);
  }
}

function validCommand(c: StudioCommand): boolean {
  switch (c.kind) {
    case "bundle":
    case "listen":
      return true;
    case "retake":
      return isStudioId(c.slice);
    case "pick":
      return isStudioId(c.slice) && Number.isInteger(c.take) && c.take >= 1;
    case "audition":
    case "revoice":
      return (
        isRole(c.role) &&
        isStudioId(c.voice) &&
        (c.section === null ||
          (Number.isInteger(c.section) && c.section >= 1 && c.section <= 4))
      );
  }
}

/** 工作室的錄音：整段（工作資料夾的 full.mp3）或一片的某一版。關卡沒過、找不到都是 null（呼叫端回 404） */
export class GetStudioAudio {
  constructor(private readonly workspace: QgWorkspace | null) {}

  async full(input: { actor: Account | null; id: string }): Promise<Uint8Array | null> {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok || !isStudioId(input.id)) return null;
    return gate.workspace.setAudio(input.id);
  }

  async take(input: {
    actor: Account | null;
    id: string;
    slice: string;
    take: number;
  }): Promise<TakeAudio | null> {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok || !isStudioId(input.id) || !isStudioId(input.slice)) return null;
    if (!Number.isInteger(input.take) || input.take < 1) return null;
    return gate.workspace.takeAudio(input.id, input.slice, input.take);
  }

  /** 一個聲音的試聽錄音（#327）；完整考卷的 voice 帶段（s2-<聲音>） */
  async audition(input: {
    actor: Account | null;
    id: string;
    voice: string;
  }): Promise<TakeAudio | null> {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok || !isStudioId(input.id) || !isStudioId(input.voice)) return null;
    return gate.workspace.auditionAudio(input.id, input.voice);
  }
}
