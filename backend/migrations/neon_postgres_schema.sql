-- Neon Lakebase Postgres Schema for Shalom Christian Matrimony
-- Execute via direct (unpooled) DATABASE_URL_UNPOOLED
-- Kept 100% aligned with SQLAlchemy models in backend/app/models/

CREATE TABLE IF NOT EXISTS users (
  id SERIAL PRIMARY KEY,
  mobile_number VARCHAR(20) NOT NULL UNIQUE,
  email VARCHAR(255) NOT NULL UNIQUE,
  password_hash VARCHAR(255),
  account_status VARCHAR(40) NOT NULL DEFAULT 'PENDING_VERIFICATION',
  role VARCHAR(30) NOT NULL DEFAULT 'CANDIDATE',
  is_mobile_verified BOOLEAN NOT NULL DEFAULT FALSE,
  is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
  last_login_at TIMESTAMP,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_users_account_status ON users (account_status);

CREATE TABLE IF NOT EXISTS refresh_tokens (
  id SERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash VARCHAR(255) NOT NULL UNIQUE,
  expires_at TIMESTAMP NOT NULL,
  is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id ON refresh_tokens (user_id);

CREATE TABLE IF NOT EXISTS otp_verifications (
  id SERIAL PRIMARY KEY,
  target VARCHAR(255) NOT NULL,
  otp_code_hash VARCHAR(255) NOT NULL,
  otp_type VARCHAR(40) NOT NULL DEFAULT 'REGISTRATION',
  attempts INTEGER NOT NULL DEFAULT 0,
  expires_at TIMESTAMP NOT NULL,
  is_used BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_otp_verifications_target ON otp_verifications (target);

CREATE TABLE IF NOT EXISTS subscription_plans (
  id SERIAL PRIMARY KEY,
  plan_code VARCHAR(30) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  price_inr INTEGER NOT NULL DEFAULT 0,
  duration_days INTEGER NOT NULL DEFAULT 30,
  contact_reveals_limit INTEGER NOT NULL DEFAULT 5,
  features JSONB NOT NULL DEFAULT '[]'::jsonb,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profiles (
  id SERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  profile_manager_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  profile_created_by VARCHAR(30) NOT NULL DEFAULT 'SELF',
  manager_name VARCHAR(100),
  manager_relationship VARCHAR(50),
  manager_contact VARCHAR(20),
  first_name VARCHAR(100) NOT NULL,
  last_name VARCHAR(100) NOT NULL,
  gender VARCHAR(20) NOT NULL,
  dob DATE,
  age INTEGER,
  marital_status VARCHAR(40) DEFAULT 'NEVER_MARRIED',
  height_cm INTEGER,
  weight_kg INTEGER,
  physical_status VARCHAR(40) DEFAULT 'NORMAL',
  mother_tongue VARCHAR(50) DEFAULT 'Kannada',
  denomination VARCHAR(50) DEFAULT 'METHODIST',
  sub_denomination VARCHAR(100),
  church_name VARCHAR(150),
  parish_or_pastor VARCHAR(150),
  is_baptized BOOLEAN NOT NULL DEFAULT TRUE,
  is_born_again BOOLEAN NOT NULL DEFAULT FALSE,
  church_activity VARCHAR(255),
  state VARCHAR(100) DEFAULT 'Karnataka',
  district VARCHAR(100) DEFAULT 'Bidar',
  city VARCHAR(100) DEFAULT 'Bidar',
  pincode VARCHAR(10),
  native_place VARCHAR(100),
  citizenship VARCHAR(50) DEFAULT 'Indian',
  residence_type VARCHAR(50),
  highest_education VARCHAR(100),
  education_field VARCHAR(100),
  institution VARCHAR(150),
  occupation_type VARCHAR(40) DEFAULT 'PRIVATE',
  occupation_title VARCHAR(100),
  employed_in VARCHAR(150),
  annual_income_min INTEGER,
  annual_income_max INTEGER,
  annual_income_currency VARCHAR(10) DEFAULT 'INR',
  work_location VARCHAR(100),
  father_name VARCHAR(100),
  father_occupation VARCHAR(100),
  father_mobile VARCHAR(20),
  mother_name VARCHAR(100),
  mother_occupation VARCHAR(100),
  mother_mobile VARCHAR(20),
  family_status VARCHAR(40) DEFAULT 'MIDDLE_CLASS',
  family_values VARCHAR(40) DEFAULT 'TRADITIONAL',
  brothers_count INTEGER DEFAULT 0,
  married_brothers_count INTEGER DEFAULT 0,
  sisters_count INTEGER DEFAULT 0,
  married_sisters_count INTEGER DEFAULT 0,
  about_family TEXT,
  diet VARCHAR(40) DEFAULT 'NON_VEGETARIAN',
  smoking VARCHAR(40) DEFAULT 'NO',
  drinking VARCHAR(40) DEFAULT 'NO',
  hobbies VARCHAR(255),
  bio TEXT,
  faith_testimony TEXT,
  partner_preferences JSONB,
  status VARCHAR(40) NOT NULL DEFAULT 'DRAFT',
  completion_percentage INTEGER NOT NULL DEFAULT 15,
  submitted_at TIMESTAMP,
  approved_at TIMESTAMP,
  rejection_reason TEXT,
  changes_requested_notes TEXT,
  approved_data_snapshot JSONB,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Additive idempotent column migrations for existing deployments
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS father_mobile VARCHAR(20);
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS mother_mobile VARCHAR(20);
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS brothers_count INTEGER DEFAULT 0;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS married_brothers_count INTEGER DEFAULT 0;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS sisters_count INTEGER DEFAULT 0;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS married_sisters_count INTEGER DEFAULT 0;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS about_family TEXT;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS diet VARCHAR(40) DEFAULT 'NON_VEGETARIAN';
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS smoking VARCHAR(40) DEFAULT 'NO';
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS drinking VARCHAR(40) DEFAULT 'NO';
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS hobbies VARCHAR(255);
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS changes_requested_notes TEXT;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS approved_data_snapshot JSONB;

CREATE INDEX IF NOT EXISTS idx_profiles_gender_status ON profiles (gender, status);
CREATE INDEX IF NOT EXISTS idx_profiles_denomination ON profiles (denomination);
CREATE INDEX IF NOT EXISTS idx_profiles_district ON profiles (district);
CREATE INDEX IF NOT EXISTS idx_profiles_age ON profiles (age);
CREATE INDEX IF NOT EXISTS idx_profiles_height_cm ON profiles (height_cm);
CREATE INDEX IF NOT EXISTS idx_profiles_highest_education ON profiles (highest_education);
CREATE INDEX IF NOT EXISTS idx_profiles_occupation_type ON profiles (occupation_type);
CREATE INDEX IF NOT EXISTS idx_profiles_annual_income_min ON profiles (annual_income_min);

CREATE TABLE IF NOT EXISTS profile_drafts (
  id SERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  current_step INTEGER NOT NULL DEFAULT 1,
  draft_data JSONB NOT NULL DEFAULT '{}'::jsonb,
  last_saved_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profile_photos (
  id SERIAL PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  r2_key VARCHAR(255) NOT NULL,
  r2_url VARCHAR(500) NOT NULL,
  thumbnail_url VARCHAR(500),
  is_primary BOOLEAN NOT NULL DEFAULT FALSE,
  order_index INTEGER NOT NULL DEFAULT 0,
  status VARCHAR(40) NOT NULL DEFAULT 'PENDING_REVIEW',
  width INTEGER,
  height INTEGER,
  file_size_bytes INTEGER,
  content_type VARCHAR(50) NOT NULL DEFAULT 'image/jpeg',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_profile_photos_profile_id ON profile_photos (profile_id);
CREATE INDEX IF NOT EXISTS idx_profile_photos_status ON profile_photos (status);

CREATE TABLE IF NOT EXISTS user_subscriptions (
  id SERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  plan_id INTEGER NOT NULL REFERENCES subscription_plans(id) ON DELETE RESTRICT,
  start_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  end_date TIMESTAMP NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
  reveals_used INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_subscriptions_user_id ON user_subscriptions (user_id);

CREATE TABLE IF NOT EXISTS payment_orders (
  id SERIAL PRIMARY KEY,
  order_id VARCHAR(100) NOT NULL UNIQUE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount_inr INTEGER NOT NULL,
  currency VARCHAR(10) NOT NULL DEFAULT 'INR',
  purpose VARCHAR(40) NOT NULL DEFAULT 'SUBSCRIPTION',
  status VARCHAR(30) NOT NULL DEFAULT 'CREATED',
  gateway_payment_id VARCHAR(100),
  gateway_signature VARCHAR(255),
  reference_id VARCHAR(100),
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  paid_at TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_payment_orders_user_id ON payment_orders (user_id);

CREATE TABLE IF NOT EXISTS contact_reveal_requests (
  id SERIAL PRIMARY KEY,
  requester_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  target_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status VARCHAR(40) NOT NULL DEFAULT 'PENDING_APPROVAL',
  requester_paid BOOLEAN NOT NULL DEFAULT FALSE,
  target_paid BOOLEAN NOT NULL DEFAULT FALSE,
  fee_per_user_inr INTEGER NOT NULL DEFAULT 499,
  completed_at TIMESTAMP,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_contact_reveal_requester ON contact_reveal_requests (requester_id);
CREATE INDEX IF NOT EXISTS idx_contact_reveal_target ON contact_reveal_requests (target_id);

CREATE TABLE IF NOT EXISTS user_interests (
  id SERIAL PRIMARY KEY,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status VARCHAR(30) NOT NULL DEFAULT 'PENDING',
  message VARCHAR(255),
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  responded_at TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE user_interests ADD COLUMN IF NOT EXISTS responded_at TIMESTAMP;
CREATE INDEX IF NOT EXISTS idx_user_interests_sender ON user_interests (sender_id);
CREATE INDEX IF NOT EXISTS idx_user_interests_receiver ON user_interests (receiver_id);

CREATE TABLE IF NOT EXISTS user_blocks (
  id SERIAL PRIMARY KEY,
  blocker_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  blocked_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reason VARCHAR(255),
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_blocks_blocker ON user_blocks (blocker_id);
CREATE INDEX IF NOT EXISTS idx_user_blocks_blocked ON user_blocks (blocked_id);

CREATE TABLE IF NOT EXISTS user_reports (
  id SERIAL PRIMARY KEY,
  reporter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reported_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  report_type VARCHAR(40) NOT NULL,
  description TEXT NOT NULL,
  evidence_url VARCHAR(500),
  status VARCHAR(40) NOT NULL DEFAULT 'PENDING',
  admin_notes TEXT,
  resolved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_reports_reporter ON user_reports (reporter_id);
CREATE INDEX IF NOT EXISTS idx_user_reports_reported ON user_reports (reported_user_id);

CREATE TABLE IF NOT EXISTS chat_messages (
  id SERIAL PRIMARY KEY,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  message_text TEXT NOT NULL DEFAULT '',
  is_read BOOLEAN NOT NULL DEFAULT FALSE,
  read_at TIMESTAMP,
  is_redacted BOOLEAN NOT NULL DEFAULT FALSE,
  redaction_reason VARCHAR(100),
  attachment_url VARCHAR(500),
  attachment_type VARCHAR(50),
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS message_text TEXT;
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS is_read BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS read_at TIMESTAMP;
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS is_redacted BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS redaction_reason VARCHAR(100);
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS attachment_url VARCHAR(500);
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS attachment_type VARCHAR(50);

CREATE INDEX IF NOT EXISTS idx_chat_messages_sender ON chat_messages (sender_id);
CREATE INDEX IF NOT EXISTS idx_chat_messages_receiver ON chat_messages (receiver_id);
CREATE INDEX IF NOT EXISTS idx_chat_messages_created ON chat_messages (created_at);

CREATE TABLE IF NOT EXISTS chat_moderation_events (
  id SERIAL PRIMARY KEY,
  message_id INTEGER,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  receiver_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  event_type VARCHAR(50) NOT NULL DEFAULT 'CONTACT_SHARING_ATTEMPT',
  severity VARCHAR(30) NOT NULL DEFAULT 'HIGH',
  detection_source VARCHAR(50) NOT NULL DEFAULT 'DETERMINISTIC_RULES',
  detection_category VARCHAR(60) NOT NULL,
  action_taken VARCHAR(30) NOT NULL DEFAULT 'REDACT',
  redacted_snippet VARCHAR(255),
  review_status VARCHAR(30) NOT NULL DEFAULT 'PENDING',
  reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
  reviewed_at TIMESTAMP,
  admin_notes TEXT,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_chat_mod_events_sender ON chat_moderation_events (sender_id);
CREATE INDEX IF NOT EXISTS idx_chat_mod_events_status ON chat_moderation_events (review_status);

CREATE TABLE IF NOT EXISTS user_chat_restrictions (
  id SERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  is_restricted BOOLEAN NOT NULL DEFAULT TRUE,
  reason VARCHAR(255) NOT NULL,
  restricted_until TIMESTAMP,
  violation_count INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profile_verifications (
  id SERIAL PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  automated_checks_passed BOOLEAN NOT NULL DEFAULT FALSE,
  checks_detail JSONB NOT NULL DEFAULT '{}'::jsonb,
  flagged_reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
  moderator_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  moderator_notes TEXT,
  rejection_reason TEXT,
  changes_requested_notes TEXT,
  verified_at TIMESTAMP,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_profile_verifications_profile_id ON profile_verifications (profile_id);

CREATE TABLE IF NOT EXISTS audit_logs (
  id SERIAL PRIMARY KEY,
  admin_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  action VARCHAR(60) NOT NULL,
  target_entity VARCHAR(50) NOT NULL,
  target_id INTEGER NOT NULL,
  old_value JSONB,
  new_value JSONB,
  reason TEXT,
  ip_address VARCHAR(50),
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_admin ON audit_logs (admin_user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs (action);
CREATE INDEX IF NOT EXISTS idx_audit_logs_target_id ON audit_logs (target_id);

CREATE TABLE IF NOT EXISTS platform_settings (
  id SERIAL PRIMARY KEY,
  key VARCHAR(100) NOT NULL UNIQUE,
  value JSONB NOT NULL,
  description TEXT,
  category VARCHAR(50) NOT NULL DEFAULT 'GENERAL',
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Seed default subscription plans idempotently
INSERT INTO subscription_plans (plan_code, name, price_inr, duration_days, contact_reveals_limit, features, is_active)
VALUES
  (
    'BASIC',
    'Basic Christian Plan',
    299,
    30,
    5,
    '["Browse verified profiles & full candidate bios","Express 5 matrimonial interests","5 Photo uploads","5 In-App Messaging with Matches","Verified Profile Badge","Mutual Contact Exchange (Up to 5 Matches)"]'::jsonb,
    TRUE
  ),
  (
    'STANDARD',
    'Standard Christian Plan',
    349,
    70,
    50,
    '["Send unlimited interests","Priority Christian matching","Regional & Bidar parish support","Unlimited In-App Messaging with Matches","Verified Profile Badge","Mutual Contact Sharing upon acceptance"]'::jsonb,
    TRUE
  ),
  (
    'PREMIUM',
    'Premium Blessed Matrimony',
    549,
    100,
    999,
    '["Send unlimited interests","Unlimited In-App Messaging with Matches","Featured profile placement","Personal relationship manager","Verified Profile Badge","Zero Unsolicited Contact Reveals Guarantee"]'::jsonb,
    TRUE
  )
ON CONFLICT (plan_code) DO NOTHING;
