import { z } from "zod";

export const SourceTypeSchema = z.enum(["WEB_SEARCH", "RSS_FEED", "DIRECT_URL"]);
export const WatchStatusSchema = z.enum([
  "ACTIVE",
  "PAUSED",
  "TRIGGERED",
  "EXPIRED",
  "ARCHIVED",
  "ERROR",
]);
export const WatchModeSchema = z.enum(["ONE_SHOT", "RECURRING"]);
export const CategorySchema = z.enum([
  "SPORTS",
  "EXAMS",
  "NEWS",
  "MEETINGS",
  "PRICE",
  "GENERAL",
]);

export type SourceType = z.infer<typeof SourceTypeSchema>;
export type WatchStatus = z.infer<typeof WatchStatusSchema>;
export type WatchMode = z.infer<typeof WatchModeSchema>;
export type CategoryType = z.infer<typeof CategorySchema>;

export const AuthConfigSchema = z.object({
  google_client_id: z.string().nullable(),
  google_enabled: z.boolean(),
  sms_enabled: z.boolean(),
  email_enabled: z.boolean(),
  search_enabled: z.boolean(),
  ai_enabled: z.boolean(),
  billing_enabled: z.boolean(),
  search_provider: z.string(),
  llm_provider: z.string(),
  email_provider: z.string(),
});

export type AuthConfig = z.infer<typeof AuthConfigSchema>;

export const SendOtpResponseSchema = z.object({
  phone_number: z.string(),
  expires_in_sec: z.number(),
  delivery: z.string(),
});

export const ChannelAvailabilitySchema = z.object({
  in_app: z.boolean().default(true),
  email: z.boolean(),
  email_reason: z.string().nullable().optional(),
  sms: z.boolean(),
  sms_reason: z.string().nullable().optional(),
  push: z.boolean().default(true),
  push_reason: z.string().nullable().optional(),
  telegram: z.boolean(),
  telegram_reason: z.string().nullable().optional(),
});

export type ChannelAvailability = z.infer<typeof ChannelAvailabilitySchema>;

export const UserQuotaSchema = z.object({
  daily_search_used: z.number(),
  daily_search_limit: z.number(),
  daily_direct_used: z.number(),
  daily_direct_limit: z.number(),
  daily_llm_used: z.number(),
  daily_llm_limit: z.number(),
  daily_email_used: z.number(),
  daily_email_limit: z.number(),
  quota_reset_date: z.string(),
});

export const UserProfileSchema = z.object({
  id: z.string().uuid(),
  email: z.string().nullable(),
  email_verified: z.boolean().default(false),
  phone_number: z.string().nullable(),
  phone_verified: z.boolean().default(false),
  auth_provider: z.string().default("GOOGLE"),
  avatar_url: z.string().nullable().optional(),
  display_name: z.string(),
  timezone: z.string(),
  plan_tier: z.string(),
  needs_profile_completion: z.boolean().default(false),
  missing_fields: z.array(z.string()).default([]),
  profile_prompt_dismissed: z.boolean().default(false),
  available_channels: ChannelAvailabilitySchema,
  has_byok_search: z.boolean(),
  has_byok_llm: z.boolean(),
  telegram_chat_id: z.string().nullable(),
  quota: UserQuotaSchema,
  active_watches_count: z.number(),
  active_watches_limit: z.number(),
  created_at: z.string(),
});

export type UserProfile = z.infer<typeof UserProfileSchema>;

export const AuthResponseSchema = z.object({
  access_token: z.string(),
  token_type: z.string(),
  expires_in: z.number(),
  is_new_user: z.boolean().default(false),
  user: UserProfileSchema,
});

export type AuthResponse = z.infer<typeof AuthResponseSchema>;

export const QuotaEstimateSchema = z.object({
  estimated_daily_checks: z.number(),
  daily_limit: z.number(),
  remaining_today: z.number(),
  is_free_source: z.boolean(),
  cost_label: z.string(),
});

export const ParseWatchResponseSchema = z.object({
  needs_clarification: z.boolean(),
  clarification_question: z.string().nullable().optional(),
  clarification_suggestions: z.array(z.string()).default([]),
  title: z.string().default(""),
  source_type: SourceTypeSchema.default("WEB_SEARCH"),
  search_query: z.string().nullable().optional(),
  target_url: z.string().nullable().optional(),
  condition_text: z.string().default(""),
  category: CategorySchema.default("GENERAL"),
  mode: WatchModeSchema.default("ONE_SHOT"),
  check_interval_sec: z.number().default(900),
  freshness_window_hrs: z.number().default(24),
  ttl_hours: z.number().default(24),
  max_ttl_hours: z.number().default(168),
  was_summarized: z.boolean().default(false),
  summary_note: z.string().nullable().optional(),
  quota_estimate: QuotaEstimateSchema.nullable().optional(),
});

export type ParseWatchResponse = z.infer<typeof ParseWatchResponseSchema>;

export const WatchSchema = z.object({
  id: z.string().uuid(),
  title: z.string(),
  user_prompt: z.string(),
  source_type: SourceTypeSchema,
  search_query: z.string().nullable(),
  target_url: z.string().nullable(),
  condition_text: z.string(),
  category: CategorySchema,
  status: WatchStatusSchema,
  mode: WatchModeSchema,
  check_interval_sec: z.number(),
  freshness_window_hrs: z.number(),
  confidence_threshold: z.number(),
  cooldown_sec: z.number(),
  notify_email: z.boolean(),
  notify_sms: z.boolean().default(false),
  notify_push: z.boolean(),
  notify_in_app: z.boolean(),
  notify_telegram: z.boolean(),
  checks_run: z.number(),
  consecutive_errors: z.number(),
  next_check_at: z.string(),
  last_checked_at: z.string().nullable(),
  last_triggered_at: z.string().nullable(),
  cooldown_until: z.string().nullable(),
  expires_at: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

export type Watch = z.infer<typeof WatchSchema>;

export const WatchListResponseSchema = z.object({
  server_now: z.string(),
  status_counts: z.record(z.string(), z.number()).default({}),
  items: z.array(WatchSchema),
});

export const AuditedSourceSchema = z.object({
  title: z.string(),
  url: z.string(),
  snippet: z.string().default(""),
  published_at: z.string().nullable().optional(),
});

export type AuditedSource = z.infer<typeof AuditedSourceSchema>;

export const CheckRunSchema = z.object({
  id: z.string().uuid(),
  watch_id: z.string().uuid(),
  outcome: z.string(),
  sources_fetched: z.number(),
  new_sources_count: z.number(),
  cache_hit: z.boolean(),
  llm_invoked: z.boolean(),
  confidence: z.number().nullable(),
  note: z.string().nullable(),
  provider_name: z.string().nullable().optional(),
  sources: z.array(AuditedSourceSchema).default([]),
  duration_ms: z.number(),
  checked_at: z.string(),
});

export type CheckRun = z.infer<typeof CheckRunSchema>;

export const WatchDetailResponseSchema = z.object({
  server_now: z.string(),
  watch: WatchSchema,
  runs: z.array(CheckRunSchema),
  runs_total: z.number(),
  runs_page: z.number(),
  runs_page_size: z.number(),
});

export const AlertSchema = z.object({
  id: z.string().uuid(),
  watch_id: z.string().uuid(),
  headline: z.string(),
  summary: z.string(),
  evidence_quote: z.string(),
  source_url: z.string(),
  confidence: z.number(),
  watch_closed: z.boolean(),
  user_action: z.string().nullable(),
  acknowledged_at: z.string().nullable(),
  triggered_at: z.string(),
});

export type WatchAlert = z.infer<typeof AlertSchema>;

export const AlertListResponseSchema = z.object({
  server_now: z.string(),
  items: z.array(AlertSchema),
});

export const TicketResponseSchema = z.object({
  ticket: z.string(),
  expires_in_sec: z.number(),
});

export const ProblemDetailSchema = z.object({
  type: z.string().optional(),
  title: z.string().optional(),
  status: z.number().optional(),
  detail: z.string().optional(),
});
