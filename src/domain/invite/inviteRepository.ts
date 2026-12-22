/** 一筆邀請：誰（inviteeId）透過誰（inviterId）的哪個碼註冊 */
export type NewInvitation = {
  inviteeId: string;
  inviterId: string;
  code: string;
  at: Date;
};

/** 發放規則要看的邀請紀錄（collection/grantRule.ts） */
export type InviteFacts = {
  /** 這個帳號是被邀請來註冊的 */
  invited: boolean;
  /** 透過這個帳號的連結註冊的朋友數 */
  friendCount: number;
};

/** 邀請碼、邀請紀錄的儲存 port（#354）。 */
export interface InviteRepository {
  /** 這個帳號沒撤銷的碼；沒有回 null */
  activeCodeOf(accountId: string): Promise<string | null>;

  /** 給這個帳號一個碼；已經有沒撤銷的就不寫（同時寫入也只會有一個），要再查一次才知道是哪個 */
  createCode(accountId: string, code: string, at: Date): Promise<void>;

  /** 沒撤銷的碼是誰的；查不到、已撤銷回 null */
  ownerOfActiveCode(code: string): Promise<string | null>;

  /** 記一筆邀請。一個人最多被邀請一次：真的寫進去回 true，已經有了回 false */
  recordInvitation(invitation: NewInvitation): Promise<boolean>;

  factsFor(accountId: string): Promise<InviteFacts>;
}
