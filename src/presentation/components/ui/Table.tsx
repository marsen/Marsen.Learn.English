import type { ReactNode, ThHTMLAttributes, TdHTMLAttributes } from "react";

/**
 * 表格：外框、橫向捲動、欄位間距都在這裡統一。
 * 用法：<Table head={<><Th>標題</Th>…</>}>{rows.map(r => <Tr><Td>…</Td></Tr>)}</Table>
 */
export function Table({ head, children }: { head?: ReactNode; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-2xl border border-border bg-surface">
      <table className="w-full text-left text-sm">
        {head && (
          <thead className="border-b border-border text-muted-foreground">
            <tr>{head}</tr>
          </thead>
        )}
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

type Align = { align?: "left" | "right" };

/**
 * 儲存格的字（className 只放排版，顏色、字級用這些參數）：
 * - tone：muted（次要資訊，例如時間）、primary（要人注意的，例如待審的編號）
 * - mono：等寬字（題組編號）
 * - size：xs（小字附註）、lg（大數字，加粗）
 */
type CellText = {
  tone?: "muted" | "primary";
  mono?: boolean;
  size?: "xs" | "lg";
};

const TONES = { muted: "text-muted-foreground", primary: "text-primary" } as const;
const CELL_SIZES = { xs: "text-xs", lg: "text-lg font-bold" } as const;

export function Th({
  align,
  className,
  ...props
}: Align & ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={["px-4 py-3 font-medium", align === "right" && "text-right", className]
        .filter(Boolean)
        .join(" ")}
      {...props}
    />
  );
}

export function Tr({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <tr
      className={["border-b border-border last:border-0", className]
        .filter(Boolean)
        .join(" ")}
    >
      {children}
    </tr>
  );
}

export function Td({
  align,
  tone,
  mono,
  size,
  className,
  ...props
}: Align & CellText & TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td
      className={[
        "px-4 py-3",
        align === "right" && "text-right",
        tone && TONES[tone],
        mono && "font-mono",
        size && CELL_SIZES[size],
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...props}
    />
  );
}
