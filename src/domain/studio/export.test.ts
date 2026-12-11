import { describe, expect, it } from "vitest";
import { exportBlockOf, exportFolderName } from "./export";

describe("匯出到資料夾（#328）", () => {
  it("只有已打包、是最新的才能匯出", () => {
    expect(exportBlockOf("fresh")).toBeNull();
  });

  it("要重新打包、還沒打包、只能組完整考卷的，都不能匯出，並說出原因", () => {
    expect(exportBlockOf("stale")).toBe("stale");
    expect(exportBlockOf("none")).toBe("none");
    expect(exportBlockOf("exam_only")).toBe("exam_only");
  });

  it("出題資料夾找不到這一套，不能匯出", () => {
    expect(exportBlockOf(null)).toBe("missing");
  });

  it("資料夾名稱是 qg-upload-年月日-時分秒，個位數補零", () => {
    expect(exportFolderName(new Date(2026, 0, 5, 9, 3, 7))).toBe(
      "qg-upload-20260105-090307",
    );
    expect(exportFolderName(new Date(2026, 11, 11, 15, 30, 45))).toBe(
      "qg-upload-20261211-153045",
    );
  });
});
