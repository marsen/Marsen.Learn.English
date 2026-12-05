import type { Account } from "@/domain/account/account";
import type { ExamSetStatus } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { isStudioId } from "@/domain/studio/slice";
import type { CommandOutcome, QgWorkspace, StudioCommand, TakeAudio } from "./ports";
import { checkStudio, type StudioGate } from "./studioGate";
import {
  parseStudioList,
  parseStudioView,
  type StudioFormatProblem,
  type StudioSetView,
} from "./studioView";

type Denied = Exclude<StudioGate, { ok: true }>;

/** 工作室首頁的一列：出題資料夾裡的完整考卷，用編號對上網站已上傳的（Sets 頁） */
export type StudioExamRow = {
  id: string;
  /** 已上傳用網站上的標題（和 Sets 頁一樣），沒上傳用出題工具取的名字 */
  title: string;
  questionCount: number | null;
  /** 網站上的狀態；沒上傳是 null */
  site: { status: ExamSetStatus; uploadedAt: Date } | null;
};

/** 工作室首頁：只列完整考卷（Marsen 2026-12-06） */
export class ListStudioItems {
  constructor(
    private readonly workspace: QgWorkspace | null,
    private readonly sets: Pick<ExamSetRepository, "listSummaries">,
  ) {}

  async execute(input: {
    actor: Account | null;
  }): Promise<
    | Denied
    | { ok: true; exams: StudioExamRow[] }
    | { ok: true; exams: null; problems: StudioFormatProblem[] }
  > {
    const gate = await checkStudio(this.workspace, input.actor);
    if (!gate.ok) return gate;
    const parsed = parseStudioList(await gate.workspace.list());
    if (!parsed.ok) return { ok: true, exams: null, problems: parsed.problems };
    const uploaded = new Map(
      (await this.sets.listSummaries({})).map((s) => [s.setId, s]),
    );
    return {
      ok: true,
      exams: parsed.items
        .filter((i) => i.kind === "exam")
        .map((i) => {
          const u = uploaded.get(i.id);
          return {
            id: i.id,
            title: u?.title ?? i.title,
            questionCount: u?.questionCount ?? i.questionCount,
            site: u ? { status: u.status, uploadedAt: u.uploadedAt } : null,
          };
        }),
    };
  }
}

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
    return parsed.ok
      ? { ok: true, view: parsed.view }
      : { ok: true, view: null, problems: parsed.problems };
  }
}

export type CommandResult =
  | { ok: true; output: string }
  | { ok: false; reason: "denied" | "badRequest" | "busy" }
  | { ok: false; reason: "failed"; output: string };

/**
 * 重錄、選版、打包、聽錄音作答：交給出題工具做。
 * 同一套題組已經有工作室發起的指令在跑時，再按會被擋下（不會同時跑兩個）。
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
    const valid =
      isStudioId(c.id) &&
      (c.kind === "bundle" ||
        c.kind === "listen" ||
        (isStudioId(c.slice) &&
          (c.kind === "retake" || (Number.isInteger(c.take) && c.take >= 1))));
    if (!valid) return { ok: false, reason: "badRequest" };
    if (this.busy.has(c.id)) return { ok: false, reason: "busy" };
    this.busy.add(c.id);
    let out: CommandOutcome;
    try {
      out = await gate.workspace.run(c);
    } finally {
      this.busy.delete(c.id);
    }
    return out.ok
      ? { ok: true, output: out.output }
      : { ok: false, reason: "failed", output: out.output };
  }

  /** 這一套現在有沒有指令在跑（畫面一進來就看得出來） */
  isBusy(id: string): boolean {
    return this.busy.has(id);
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
}
