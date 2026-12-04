-- Supabase > SQL Editor mein run karo
create table if not exists uploads (
  id uuid primary key default gen_random_uuid(),
  platform text not null check (platform in ('youtube','instagram')),
  video_key text not null,
  file_hash text,
  slot text,
  status text not null default 'processing'
    check (status in ('processing','success','failed')),
  attempts int not null default 1,
  link text,
  error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (platform, video_key)          -- duplicate upload protection
);
create index if not exists uploads_hash_idx on uploads (platform, file_hash);
alter table uploads enable row level security; -- service_role key bypass karti hai
