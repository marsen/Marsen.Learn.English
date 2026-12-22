/**
 * 邀請碼（#354）：12 字 base64url（72 bit 隨機），跟帳號、email 無關。
 * 它是要貼給別人的公開識別，不是憑證，所以明文存（要能再顯示給本人）。
 */
export const INVITE_CODE_LENGTH = 12;

const INVITE_CODE = new RegExp(`^[A-Za-z0-9_-]{${INVITE_CODE_LENGTH}}$`);

/** 格式對不對；查不查得到、有沒有效另看 application/invite/resolveInvite.ts */
export function isInviteCode(value: string): boolean {
  return INVITE_CODE.test(value);
}
