CREATE TABLE "stats_monthly" (
	"month" text PRIMARY KEY NOT NULL,
	"guest_browsers" integer NOT NULL,
	"login_sent" integer NOT NULL,
	"login_used" integer NOT NULL,
	"closed_at" timestamp with time zone NOT NULL
);
--> statement-breakpoint
CREATE TABLE "stats_monthly_sets" (
	"month" text NOT NULL,
	"set_id" text NOT NULL,
	"guest_started" integer NOT NULL,
	"guest_submitted" integer NOT NULL,
	"score_sum" integer NOT NULL,
	"total_sum" integer NOT NULL,
	"perfect" integer NOT NULL,
	CONSTRAINT "stats_monthly_sets_month_set_id_pk" PRIMARY KEY("month","set_id")
);
--> statement-breakpoint
ALTER TABLE "stats_monthly_sets" ADD CONSTRAINT "stats_monthly_sets_month_stats_monthly_month_fk" FOREIGN KEY ("month") REFERENCES "public"."stats_monthly"("month") ON DELETE no action ON UPDATE no action;