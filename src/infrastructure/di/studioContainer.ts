import {
  GetStudioAudio,
  GetStudioSet,
  RunStudioCommand,
} from "@/application/studio/studio";
import type { QgWorkspace } from "@/application/studio/ports";
import { checkStudio } from "@/application/studio/studioGate";
import type { Account } from "@/domain/account/account";
import { env } from "@/infrastructure/config/env";
import { QgCliWorkspace } from "@/infrastructure/studio/qgCliWorkspace";
import { FolderSetExporter } from "@/infrastructure/studio/folderSetExporter";
import { ExportStudioSets } from "@/application/studio/exportSets";
import type { SetExporter } from "@/application/studio/ports";

/**
 * Composition Root（工作室，#291）。
 * 正式環境、或沒設 STUDIO_QG_RESULTS → 沒有出題資料夾（workspace 是 null），每個用例都當作工作室不存在。
 */
const workspace: QgWorkspace | null = env.studio
  ? new QgCliWorkspace(env.studio.resultsDir, env.studio.generatorDir)
  : null;

/** 匯出到資料夾（#328）的目的地：工作室開著、而且設了 STUDIO_EXPORT_DIR 才有 */
const exporter: SetExporter | null = env.studio?.exportDir
  ? new FolderSetExporter(env.studio.exportDir, process.platform)
  : null;

/** 同一個物件才擋得住「同一套題組同時跑兩個指令」 */
const runner = new RunStudioCommand(workspace);

/** 工作室有沒有開（環境關卡）：Sets 頁要不要放「修改」 */
export const studioEnabled = workspace !== null;

export const getStudioSet = () => new GetStudioSet(workspace);
export const runStudioCommand = () => runner;
export const getStudioAudio = () => new GetStudioAudio(workspace);
export const exportStudioSets = () =>
  new ExportStudioSets(workspace, exporter, () => new Date());

/** 只過兩道關卡（工作室底下每一頁的外框用；各頁、伺服器端動作、錄音的用例自己還會再檢查一次） */
export const checkStudioAccess = (actor: Account | null) => checkStudio(workspace, actor);
