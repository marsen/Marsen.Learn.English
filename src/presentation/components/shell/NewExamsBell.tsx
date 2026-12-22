"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import type { NewExamsView } from "@/application/collection/newExams";
import { HoldingSourceLabel } from "@/presentation/components/exam/HoldingSourceLabel";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

const EMPTY: NewExamsView = { exams: [], unseenSetIds: [] };

type State = { view: NewExamsView; markSeen: () => void };

/**
 * 面板的位置：手機對齊頂列（鈴鐺外層 md 以下不是 relative，定位跟著黏頂的頂列）左右各留 12px；
 * 電腦對齊鈴鐺右邊、寬 18rem。高度不超過螢幕（扣掉頂列和留白）。
 */
const PANEL =
  "absolute top-full mt-2 max-md:inset-x-3 md:right-0 md:w-72 max-h-[calc(100dvh-5rem)]";

const NewExamsContext = createContext<State | null>(null);

/**
 * 新考卷通知的資料（#370）：手機頂列、電腦上方列各有一個鈴鐺，共用這一份，只拿一次。
 * 每次換頁重新拿：發放規則在考卷清單、總覽的頁面裡跑，頁面畫完之後再拿才看得到剛送的。
 * 只有學生才包這一層（AppShell 決定），沒包的地方鈴鐺不出現。
 */
export function NewExamsProvider({
  load,
  markSeen,
  children,
}: {
  load: () => Promise<NewExamsView>;
  markSeen: (setIds: string[]) => Promise<void>;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const [view, setView] = useState<NewExamsView>(EMPTY);

  useEffect(() => {
    let alive = true;
    void load().then((v) => {
      if (alive) setView(v);
    });
    return () => {
      alive = false;
    };
  }, [pathname, load]);

  const seen = useCallback(() => {
    const ids = view.unseenSetIds;
    if (ids.length === 0) return;
    setView((v) => ({ ...v, unseenSetIds: [] }));
    void markSeen(ids);
  }, [view.unseenSetIds, markSeen]);

  return (
    <NewExamsContext.Provider value={{ view, markSeen: seen }}>
      {children}
    </NewExamsContext.Provider>
  );
}

/**
 * 頂列的新考卷通知（像 LINE、FB 的未讀紅點）：有沒看過的新考卷時鈴鐺上有紅點和數字；
 * 點開才列出「你有 N 份新考卷：…」，每份標題上面標怎麼來的（#385、#388），點考卷名稱直接去考。點開就算看過，紅點消失；
 * 面板裡的考卷留到第一次開考（跟卡片上的「新」一樣）。不會自己跳出來。
 * 手機 44×44 好點。面板：電腦靠右對齊鈴鐺；手機的鈴鐺右邊還有語言、選單，靠右對齊會超出螢幕左邊，
 * 所以手機改成對齊整條頂列、左右各留 12px（PANEL）。考卷多時面板裡捲動，不超出螢幕下緣。
 */
export function NewExamsBell() {
  const ctx = useContext(NewExamsContext);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent | TouchEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("touchstart", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("touchstart", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!ctx) return null;
  const { view, markSeen } = ctx;
  return (
    <div ref={box} className="md:relative">
      <NewExamsBellView
        exams={view.exams}
        unseen={view.unseenSetIds.length}
        open={open}
        onToggle={() => {
          if (!open) markSeen();
          setOpen(!open);
        }}
        onPick={() => setOpen(false)}
      />
    </div>
  );
}

/** 鈴鐺＋面板的畫面（狀態在 NewExamsBell；拆開來讓伺服器端畫得出來，測試用） */
export function NewExamsBellView({
  exams,
  unseen,
  open,
  onToggle,
  onPick,
}: {
  exams: NewExamsView["exams"];
  unseen: number;
  open: boolean;
  onToggle: () => void;
  onPick: () => void;
}) {
  const t = useTranslations("newExams");
  return (
    <>
      <button
        type="button"
        onClick={onToggle}
        aria-label={unseen > 0 ? t("openUnseen", { count: unseen }) : t("open")}
        aria-expanded={open}
        className="relative grid h-11 w-11 place-items-center rounded-lg hover:bg-muted md:h-9 md:w-9"
      >
        <BellIcon />
        {unseen > 0 && (
          <span className="absolute top-1 right-1 grid h-5 min-w-5 place-items-center rounded-full bg-destructive px-1 text-xs leading-none font-semibold text-destructive-foreground">
            {unseen}
          </span>
        )}
      </button>
      {open && (
        <div
          role="dialog"
          aria-label={t("open")}
          className={`${PANEL} z-40 overflow-y-auto rounded-xl border border-border bg-surface p-3 shadow-lg`}
        >
          {exams.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("empty")}</p>
          ) : (
            <>
              <p className="text-sm font-medium text-heading">
                {t("title", { count: exams.length })}
              </p>
              <ul className="mt-1 grid">
                {exams.map((e) => (
                  <li key={e.setId}>
                    <LocaleAnchor
                      href={`/exam/${e.setId}`}
                      onClick={onPick}
                      className="flex min-h-11 items-center rounded-lg px-2 py-1 text-primary hover:bg-muted md:min-h-9"
                    >
                      <span className="min-w-0 wrap-anywhere">
                        <HoldingSourceLabel source={e.source} />
                        <span className="mt-0.5 block">{e.title}</span>
                      </span>
                    </LocaleAnchor>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </>
  );
}

function BellIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      className="h-5 w-5"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M6 9a6 6 0 0 1 12 0c0 5 2 6.5 2 6.5H4S6 14 6 9" />
      <path d="M10 19a2 2 0 0 0 4 0" />
    </svg>
  );
}
