// 步驟：review（人）— 人工審稿放行
// 讀：meta.json 的指紋鏈　寫：審稿記錄（誰、何時）登記進 meta.json
// 放行要求：驗證與盲答都是最新且通過（盲答可有警示）。審稿後再改逐字稿，審稿就標「過期」。
import { resolve } from "node:path";
import { StepError } from "../core/errors.mjs";
import { checkChain, loadMeta, readSet } from "../core/meta.mjs";

export default {
  name: "review",
  kind: "human",
  needs: ["meta.json"],
  produces: [],
  run({ args, flags, content }) {
    const dir = resolve(args[0]);
    const by = flags.by ?? "";
    if (!by) throw new StepError("用法：review <set 資料夾> --by 姓名", 2);
    const state = Object.fromEntries(checkChain(loadMeta(dir), readSet(dir), content).map((o) => [o.stage, o.state]));
    if (state.validate !== "ok" || !["ok", "warned"].includes(state.blind)) {
      throw new StepError("驗證與盲答必須是最新且通過（盲答可有警示）才能審核，先跑 status 看哪裡過期", 1);
    }
    return { dir, stamps: [{ stage: "review", extra: { by } }], stdout: `已登記 ${by} 審核` };
  },
};
