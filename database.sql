-- Enable UUID
create extension if not exists "uuid-ossp";

-- =========================
-- 1. USERS TABLE (LOGIN)
-- =========================
create table users (
  id uuid primary key default uuid_generate_v4(),
  name text not null,
  email text unique not null,
  password text not null,
  role text check (role in ('admin','student')) not null,
  avatar_url text not null,
  created_at timestamp default now()
);

-- =========================
-- 2. ADMINS TABLE
-- =========================
create table admins (
  id uuid primary key default uuid_generate_v4(),
  user_id uuid references users(id) on delete cascade,
  designation text,
  created_at timestamp default now()
);

-- =========================
-- 3. COURSES TABLE
-- =========================
create table courses (
  id uuid primary key default uuid_generate_v4(),
  course_name text not null,
  course_code text unique not null,
  department text,
  credits int,
  created_at timestamp default now()
);

-- =========================
-- 4. STUDENTS TABLE
-- =========================
create table students (
  id uuid primary key default uuid_generate_v4(),
  user_id uuid references users(id) on delete cascade,
  roll_number text unique not null,
  dob date,
  gender text,
  phone text,
  address text,
  course_id uuid references courses(id) on delete set null,
  year text,
  created_at timestamp default now()
);

-- =========================
-- 5. ENROLLMENTS TABLE
-- =========================
create table enrollments (
  id uuid primary key default uuid_generate_v4(),
  student_id uuid references students(id) on delete cascade,
  course_id uuid references courses(id) on delete cascade,
  semester text,
  status text check (status in ('active','completed')) default 'active',
  created_at timestamp default now()
);

-- =========================
-- 6. ATTENDANCE TABLE
-- =========================
create table attendance (
  id uuid primary key default uuid_generate_v4(),
  student_id uuid references students(id) on delete cascade,
  course_id uuid references courses(id) on delete cascade,
  date date not null,
  status text check (status in ('present','absent')) not null,
  created_at timestamp default now()
);

-- =========================
-- 7. MARKS TABLE
-- =========================
create table marks (
  id uuid primary key default uuid_generate_v4(),
  student_id uuid references students(id) on delete cascade,
  course_id uuid references courses(id) on delete cascade,
  exam_type text,
  marks_obtained int,
  total_marks int,
  grade text,
  created_at timestamp default now()
);

-- =========================
-- 8. REPORTS TABLE
-- =========================
create table reports (
  id uuid primary key default uuid_generate_v4(),
  student_id uuid references students(id) on delete cascade,
  semester text,
  gpa float,
  remarks text,
  generated_at timestamp default now()
);

-- =========================
-- 9. NOTIFICATIONS TABLE
-- =========================
create table notifications (
  id uuid primary key default uuid_generate_v4(),
  title text,
  message text,
  target_role text check (target_role in ('admin','student')),
  created_at timestamp default now()
);