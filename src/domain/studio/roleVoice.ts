/**
 * 整個角色換聲音（#327）：工作室列出每個角色現在的聲音、能換成哪些聲音。
 * 資料來自出題工具 `studio` 的 roles（generator/src/role_voice.py）。
 */

export const ROLES = ["A", "B"] as const;
export type Role = (typeof ROLES)[number];

export function isRole(v: unknown): v is Role {
  return typeof v === "string" && (ROLES as readonly string[]).includes(v);
}

export type VoiceCandidate = {
  /** 聲音代號，例如 breeze-gb-m-middle-1 */
  id: string;
  engine: string;
  canSpell: boolean;
  /** 拼字經人聽過（canSpell 但還沒人聽過的，名單上暫時當能拼字） */
  spellChecked: boolean;
  /** 這個角色現在的聲音 */
  current: boolean;
  /** 換上要錄幾片（這個聲音沒念過的片段）；0＝這套錄過，換回來不用重錄 */
  toRecord: number;
  /** 已經有試聽錄音 */
  audition: boolean;
};

export type RoleVoices = {
  /** 完整考卷裡是第幾段（換的是那一段的題組）；單一題組是 null */
  section: number | null;
  role: Role;
  /** 這個角色在這套負責拼字 */
  speller: boolean;
  voice: {
    id: string;
    engine: string;
    accent: string | null;
    gender: string | null;
    age: string | null;
  };
  candidates: VoiceCandidate[];
};

/** 候選聲音的狀態：目前的聲音／錄過（換回來不用重錄）／換上要重錄 */
export type CandidateState = "current" | "recorded" | "record";

export function candidateState(c: VoiceCandidate): CandidateState {
  if (c.current) return "current";
  return c.toRecord === 0 ? "recorded" : "record";
}

/**
 * 試聽錄音網址裡的聲音：完整考卷要帶段（s2-<聲音>，和片段編號同一種寫法，見 examSliceOf）；單一題組就是聲音代號。
 */
export function auditionKey(section: number | null, voice: string): string {
  return section === null ? voice : `s${section}-${voice}`;
}

/** 一個角色在畫面上的代號（完整考卷各段的 A 分得開） */
export function roleKey(r: Pick<RoleVoices, "section" | "role">): string {
  return r.section === null ? r.role : `s${r.section}-${r.role}`;
}
