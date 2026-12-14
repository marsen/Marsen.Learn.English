CREATE UNIQUE INDEX "exam_set_holdings_grant_uq" ON "exam_set_holdings" USING btree ("account_id","source","source_ref") WHERE "exam_set_holdings"."source_ref" IS NOT NULL;--> statement-breakpoint
-- 重跑 #368 回填（#370）：補上 #368 上線後、舊版開考沒寫到的（取得時間＝第一次開始考）。可以重跑
INSERT INTO "exam_set_holdings" ("account_id", "set_id", "scope", "source", "acquired_at")
SELECT "account_id", "set_id", 'full', 'legacy', min("started_at")
FROM "exam_attempts"
WHERE "account_id" IS NOT NULL
GROUP BY "account_id", "set_id"
ON CONFLICT DO NOTHING;--> statement-breakpoint
-- 既有會員保留現在考得到的全部（#370）：學生、老師 × 合格的上架考卷＋公開考卷（＝舊版 canTake）。
-- 上架但待審的不補：舊版考不到，它們在可解鎖池裡，照發放規則給。可以重跑
INSERT INTO "exam_set_holdings" ("account_id", "set_id", "scope", "source", "acquired_at")
SELECT r."account_id", s."set_id", 'full', 'legacy', now()
FROM (SELECT DISTINCT "account_id" FROM "account_roles" WHERE "role" IN ('student', 'teacher')) r
CROSS JOIN "exam_sets" s
WHERE s."deleted_at" IS NULL
  AND ((s."access" = 'members' AND s."status" = 'approved') OR s."access" = 'public')
ON CONFLICT DO NOTHING;
