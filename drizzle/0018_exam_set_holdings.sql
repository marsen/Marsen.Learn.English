CREATE TABLE "exam_set_holdings" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"account_id" uuid NOT NULL,
	"set_id" text NOT NULL,
	"scope" text NOT NULL,
	"source" text NOT NULL,
	"source_ref" text,
	"acquired_at" timestamp with time zone NOT NULL,
	"released_at" timestamp with time zone,
	"max_uses" integer
);
--> statement-breakpoint
ALTER TABLE "exam_set_holdings" ADD CONSTRAINT "exam_set_holdings_account_id_accounts_id_fk" FOREIGN KEY ("account_id") REFERENCES "public"."accounts"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE UNIQUE INDEX "exam_set_holdings_active_uq" ON "exam_set_holdings" USING btree ("account_id","set_id","scope") WHERE "exam_set_holdings"."released_at" IS NULL;--> statement-breakpoint
-- 既有作答回填擁有（#368）：會員考過的題組（含路人考過、登入後認領的）各一筆整份，取得時間＝第一次開始考的時間。可以重跑
INSERT INTO "exam_set_holdings" ("account_id", "set_id", "scope", "source", "acquired_at")
SELECT "account_id", "set_id", 'full', 'legacy', min("started_at")
FROM "exam_attempts"
WHERE "account_id" IS NOT NULL
GROUP BY "account_id", "set_id"
ON CONFLICT DO NOTHING;
