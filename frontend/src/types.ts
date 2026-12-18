export type PageId =
  | 'overview'
  | 'create-post'
  | 'media-library'
  | 'calendar'
  | 'scheduled'
  | 'queue'
  | 'published'
  | 'failed'
  | 'accounts'
  | 'channels'
  | 'ai-assistant'
  | 'automation'
  | 'analytics'
  | 'activity-logs'
  | 'api-config'
  | 'settings';

export interface User {
  id: number;
  email: string;
  username: string;
  full_name: string;
  role: string;
  has_api_token: boolean;
  last_login_at: string | null;
}

export interface Workspace {
  id: number;
  name: string;
  slug: string;
  niche: string;
  target_audience: string;
  language: string;
  timezone: string;
  default_hashtags: string;
  default_schedule_json: Record<string, unknown>;
  folder_name: string;
  is_active: boolean;
  stats: {
    accounts: number;
    media_files: number;
    posts: number;
  };
}

export interface SocialAccount {
  id: number;
  workspace_id: number;
  platform: 'youtube' | 'instagram' | 'tiktok' | 'facebook';
  external_account_id: string;
  username: string;
  display_name: string;
  avatar_url: string;
  account_type: string;
  connection_status: string;
  eligibility_status: string;
  audit_status: string;
  capabilities: Record<string, unknown>;
  quota_info: Record<string, unknown>;
  is_active: boolean;
  token_status: string;
  has_refresh_token: boolean;
  token_expires_at: string | null;
  scopes: string;
}

export interface MediaFileItem {
  id: number;
  workspace_id: number;
  original_filename: string;
  stored_filename: string;
  sha256_hash: string;
  mime_type: string;
  media_kind: 'video' | 'image';
  file_size_bytes: number;
  duration_sec: number | null;
  width: number | null;
  height: number | null;
  aspect_ratio: string;
  video_codec: string;
  audio_codec: string;
  fps: number | null;
  validation_status: 'valid' | 'warning' | 'invalid' | 'pending';
  validation_notes: {
    errors?: string[];
    warnings?: string[];
    platforms?: Record<string, { compatible: boolean; suggested_format?: string; notes?: string; reason?: string }>;
  };
  source_type: string;
  has_thumbnail: boolean;
  thumbnail_url: string | null;
  stream_url: string;
  platform_badges: Array<{ platform: string; status: string }>;
  used_platforms: string[];
  usage_status: 'ready' | 'scheduled' | 'published';
  created_at: string;
}

export interface UploadJobItem {
  id: number;
  workspace_id: number;
  post_id: number | null;
  post_platform_id: number;
  title: string;
  platform: string;
  account_name: string;
  status: string;
  progress_pct: number;
  retry_count: number;
  max_retries: number;
  scheduled_for: string | null;
  next_retry_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  error_code: string | null;
  error_message: string | null;
  attempts: Array<{
    id: number;
    attempt_number: number;
    status: string;
    started_at: string | null;
    finished_at: string | null;
    response_summary: string;
    error_detail: string;
  }>;
  publish_results: Array<{
    external_post_id: string;
    external_url: string;
    actual_privacy_status: string;
    publish_state: string;
    platform_notice: string;
    published_at: string | null;
  }>;
  created_at: string | null;
}

export interface NotificationItem {
  id: number;
  workspace_id: number | null;
  type: string;
  severity: 'info' | 'success' | 'warning' | 'error';
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface ApiConfigItem {
  provider: 'youtube' | 'meta' | 'tiktok' | 'gemini';
  client_id: string;
  has_secret: boolean;
  secret_masked: string;
  redirect_uri: string;
  scopes: string;
  app_review_status: string;
  audit_status: string;
  model_name: string;
  extra_config: Record<string, unknown>;
  connected_accounts: number;
  last_tested_at: string | null;
  last_test_status: string;
  last_test_message: string;
}
