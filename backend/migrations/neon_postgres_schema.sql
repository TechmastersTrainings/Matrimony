-- Neon Lakebase Postgres Schema for Shalom Christian Matrimony
-- Execute via direct (unpooled) DATABASE_URL_UNPOOLED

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
  mother_name VARCHAR(100),
  mother_occupation VARCHAR(100),
  family_status VARCHAR(40) DEFAULT 'MIDDLE_CLASS',
  family_values VARCHAR(40) DEFAULT 'TRADITIONAL',
  bio TEXT,
  faith_testimony TEXT,
  partner_preferences JSONB,
  status VARCHAR(40) NOT NULL DEFAULT 'DRAFT',
  completion_percentage INTEGER NOT NULL DEFAULT 15,
  submitted_at TIMESTAMP,
  approved_at TIMESTAMP,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_profiles_gender_status ON profiles (gender, status);
CREATE INDEX IF NOT EXISTS idx_profiles_denomination ON profiles (denomination);
CREATE INDEX IF NOT EXISTS idx_profiles_district ON profiles (district);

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

CREATE TABLE IF NOT EXISTS user_interests (
  id SERIAL PRIMARY KEY,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status VARCHAR(30) NOT NULL DEFAULT 'PENDING',
  message TEXT,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_messages (
  id SERIAL PRIMARY KEY,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  content TEXT NOT NULL,
  is_moderated BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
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
