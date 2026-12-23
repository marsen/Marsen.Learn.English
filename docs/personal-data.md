# 個人資料：刪除、查詢申請和定期清理（人工）

隱私權政策（`/privacy`，#392）承諾的事，程式不會自動做，照這裡人工處理。SQL 到 Neon 的 SQL Editor 執行，**先確認選的是正式資料庫的分支**。

## 收到刪除帳號的申請

### 1. 確認是本人

寄件地址可以偽造，也可能有人寫別人的 email。先寄一封信到**登入用的 email**，本人回覆後再刪。

期限（個人資料保護法第 13 條）：更正、停止利用、刪除 30 日內，查詢、閱覽、複製本 15 日內。

### 2. 先查

只刪 `accounts` 不夠：

- 帳號的作答不會跟著刪，只會脫鉤（`exam_attempts.account_id` 變成空的），之後就找不到是誰的
- 登入碼紀錄（`login_tokens`）只有 email，跟帳號沒有關聯，不會跟著刪
- 沒登入時的作答，要用 email 找，只能靠登入碼紀錄裡的瀏覽器代碼（`guest_id`），所以要**先處理它，最後才刪登入碼紀錄**

把 `user@example.com` 換成登入用的 email（小寫），三段分開執行：

```sql
-- 帳號和角色
SELECT a.id, a.email, a.created_at, array_agg(r.role) AS roles
FROM accounts a LEFT JOIN account_roles r ON r.account_id = a.id
WHERE a.email = 'user@example.com'
GROUP BY a.id;
```

```sql
-- 對得到的未登入作答；other_emails 有值＝這個瀏覽器也有別人申請過登入碼
SELECT t.id, t.set_id, t.started_at, t.submitted_at, t.score,
  (SELECT array_agg(DISTINCT o.email) FROM login_tokens o
   WHERE o.guest_id = t.guest_id AND o.email <> 'user@example.com') AS other_emails
FROM exam_attempts t
WHERE t.account_id IS NULL
  AND t.guest_id IN (SELECT guest_id FROM login_tokens WHERE email = 'user@example.com');
```

```sql
-- 老師、管理員才會有：有任何一筆，accounts 就刪不掉
SELECT
  (SELECT count(*) FROM exam_sets s WHERE s.uploaded_by = a.id) AS uploads,
  (SELECT count(*) FROM exam_set_reviews v WHERE v.reviewer_id = a.id) AS reviews,
  (SELECT count(*) FROM exam_review_log l WHERE l.reviewer_id = a.id) AS review_log
FROM accounts a WHERE a.email = 'user@example.com';
```

- `other_emails` 沒有值，也可能是別人的：沒登入過、或用 Google 登入的人看不出來。筆數或時間不合理就先問申請人
- `other_emails` 有值：共用的瀏覽器，作答可能是別人的。先問申請人是哪幾次，下一步第一段改成只刪確定的那幾筆（`WHERE id IN (…)`）
- 第三段有任何一個不是 0：先不要做下一步，個別處理。題組和費用紀錄還要用，不能直接刪（政策 7.5 寫明個別處理）

### 3. 刪除

四段一起執行，順序不要改：

```sql
BEGIN;
-- 1. 對得到的未登入作答（要在刪登入碼紀錄之前）
DELETE FROM exam_attempts
WHERE account_id IS NULL
  AND guest_id IN (SELECT guest_id FROM login_tokens WHERE email = 'user@example.com');
-- 2. 帳號內的作答（要在刪帳號之前）
DELETE FROM exam_attempts
WHERE account_id = (SELECT id FROM accounts WHERE email = 'user@example.com');
-- 3. 登入碼紀錄
DELETE FROM login_tokens WHERE email = 'user@example.com';
-- 4. 帳號；角色、擁有的考卷、邀請碼、邀請紀錄會一起刪
DELETE FROM accounts WHERE email = 'user@example.com';
COMMIT;
```

再跑一次第 2 步，三段都應該沒有資料。

### 4. 申請人給成績頁網址的未登入作答

政策 7.6：對不到 email，或從來沒登入過，只要給得出成績頁網址、又能確認是本人，也要刪。這種申請人可能沒有登入用的 email，不用做上面第 1～3 步。

1. 網址最後一段就是作答編號：`/zh-TW/exam/result/<作答編號>`（`?` 後面的不算）。先查：

   ```sql
   SELECT id, account_id, set_id, started_at, submitted_at, score, total, answers
   FROM exam_attempts
   WHERE id = '<作答編號>';
   ```

2. 看 `account_id`：
   - 空的：未登入的作答，往下做
   - 有值：這筆已經在某個帳號裡，不要照這裡刪，也不要告訴對方是哪個帳號；請對方照上面第 1 步，用登入用的 email 申請
   - 查不到：可能已經清掉了，或網址不完整，回信請對方確認
3. 只有網址還不夠（網址可能是別人轉傳的）。請對方附**成績頁截圖**：那一頁只有當初考試的瀏覽器打得開。核對截圖上的分數、每題的答案跟查到的一樣。對方清過瀏覽器資料或超過 90 天、已經打不開的，**刪除的申請**可以改請對方說明考了哪一份、什麼時候考、幾分，合理相符才算
4. 核對後只刪那一筆，不要用 `guest_id` 一次刪同一個瀏覽器的其他作答（可能是別人的）：

   ```sql
   DELETE FROM exam_attempts
   WHERE id = '<作答編號>' AND account_id IS NULL;
   ```

對不上就不刪，回信只說無法確認是本人，不要告訴對方哪裡不對。

查詢、複製本的申請也照這樣核對，但一定要有截圖（知道考了哪一份、幾分的，可能只是拿到轉傳網址的人），只給那一筆。

### 5. 資料庫以外的

- 意見回饋：到 Google 表單的回覆（有連試算表的話，試算表也要）找，申請人有要求就刪
- 來信：`admin@marsen.me` 信箱裡的往來信件，申請人有要求就刪；處理完再刪這次申請的信
- 錯誤紀錄（Cloud Run 的 log）、寄信服務的寄送紀錄、已經給 AI 服務的審稿意見：能刪的才刪，政策 7.5 寫的是「依本網站得行使之範圍處理」

最後回信告訴申請人處理好了。之後同一個 email 再登入，會是新的帳號。

## 收到查詢、複製本的申請

一樣先確認是本人（上面第 1 步）。先跑「先查」的三段，再跑下面這段，整理後回信。未登入的作答可能是別人的，確定是申請人的才給。雜湊過的代碼（登入碼、IP、瀏覽器）不用給。別人的資料不要給：`other_emails`、邀請紀錄裡對方的帳號編號，以及申請人是受邀人時的邀請碼。

```sql
SELECT 'attempt' AS kind, to_jsonb(t) - 'guest_id' AS data FROM exam_attempts t
WHERE t.account_id = (SELECT id FROM accounts WHERE email = 'user@example.com')
UNION ALL
SELECT 'holding', to_jsonb(h) FROM exam_set_holdings h
WHERE h.account_id = (SELECT id FROM accounts WHERE email = 'user@example.com')
UNION ALL
SELECT 'invite_code', to_jsonb(c) FROM invite_codes c
WHERE c.account_id = (SELECT id FROM accounts WHERE email = 'user@example.com')
UNION ALL
SELECT 'invitation', to_jsonb(i) FROM invitations i
WHERE (SELECT id FROM accounts WHERE email = 'user@example.com') IN (i.invitee_id, i.inviter_id)
UNION ALL
SELECT 'login_code', to_jsonb(k) - 'token_hash' - 'code_hash' - 'guest_id' - 'ip_hash' FROM login_tokens k
WHERE k.email = 'user@example.com';
```

老師、管理員另外查審稿紀錄（`exam_set_reviews`、`exam_review_log`）和上傳紀錄（`exam_sets.uploaded_by`）。確定是申請人的未登入作答，用「先查」列出的 `id` 再查 `exam_attempts` 的 `answers`、`total`、`results`。申請人給成績頁網址的，照上面「申請人給成績頁網址的未登入作答」核對後，用網址裡的編號查。未登入的作答，`results` 只給題號、作答和對錯（`number`、`given`、`correct`），拿掉 `expected`、`accepted`：那是正解，未登入的人在網站上看不到。意見回饋和來信到 Google 表單、信箱找。

## 定期清理

程式目前不會自動清，登入碼紀錄和路人作答只增不減。清理機制做好之前（marsen/Marsen.Backlog#342），定期（例如每月一次）人工清。

**清掉登入碼紀錄，就失去把路人作答對回 email 的線索**：之後那個人申請刪除，除非給得出成績頁網址，不然就找不到他沒登入時的作答。所以順序是先清作答、再清登入碼紀錄，而且還對得到作答的登入碼紀錄先留著，等作答滿 90 天一起清。

先看會清掉幾筆：

```sql
SELECT
  (SELECT count(*) FROM exam_attempts
   WHERE account_id IS NULL AND started_at < now() - interval '90 days') AS old_guest_attempts,
  (SELECT count(*) FROM login_tokens
   WHERE expires_at < now() - interval '1 day') AS expired_login_tokens;
```

登入碼紀錄實際清掉的會比較少：還對得到未登入作答的先留著。

再清：

```sql
BEGIN;
-- 沒人認領的舊路人作答：瀏覽器識別碼最多 90 天，過了連本人也打不開
DELETE FROM exam_attempts
WHERE account_id IS NULL AND started_at < now() - interval '90 days';
-- 過期的登入碼紀錄：最近一天的留著（寄送次數的限制要看 24 小時內的紀錄）
DELETE FROM login_tokens k
WHERE k.expires_at < now() - interval '1 day'
  AND NOT EXISTS (
    SELECT 1 FROM exam_attempts t
    WHERE t.account_id IS NULL AND t.guest_id = k.guest_id
  );
COMMIT;
```
