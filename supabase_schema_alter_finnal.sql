-- Jalankan di SQL Editor Supabase. Aman untuk database lama maupun baru, dan boleh diulang.
BEGIN;
CREATE TABLE IF NOT EXISTS public.earthquakes_clean (
    id TEXT PRIMARY KEY,
    magnitude DOUBLE PRECISION NOT NULL CHECK (magnitude >= 0),
    magnitude_category TEXT CHECK (magnitude_category IN ('Minor','Light','Moderate','Strong')),
    place TEXT, event_time TIMESTAMPTZ,
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    depth_km DOUBLE PRECISION,
    depth_category TEXT CHECK (depth_category IN ('Shallow','Intermediate','Deep')),
    magnitude_type TEXT, alert TEXT, tsunami INTEGER, significance INTEGER, event_type TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.earthquakes_clean
    ADD COLUMN IF NOT EXISTS event_date DATE,
    ADD COLUMN IF NOT EXISTS event_hour INTEGER,
    ADD COLUMN IF NOT EXISTS day_of_week TEXT,
    ADD COLUMN IF NOT EXISTS region TEXT;
CREATE INDEX IF NOT EXISTS earthquakes_event_time_idx ON public.earthquakes_clean (event_time DESC);
CREATE INDEX IF NOT EXISTS earthquakes_region_idx ON public.earthquakes_clean (region);
CREATE TABLE IF NOT EXISTS public.earthquakes_summary (
    magnitude_category TEXT PRIMARY KEY, total_events BIGINT, average_magnitude DOUBLE PRECISION,
    maximum_magnitude DOUBLE PRECISION, average_depth_km DOUBLE PRECISION,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.earthquakes_summary ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS public.earthquakes_depth_summary (
    depth_category TEXT PRIMARY KEY, total_events BIGINT, average_magnitude DOUBLE PRECISION,
    maximum_magnitude DOUBLE PRECISION, average_depth_km DOUBLE PRECISION,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.earthquakes_depth_summary ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS public.earthquakes_daily_summary (
    event_date DATE PRIMARY KEY, total_events BIGINT, average_magnitude DOUBLE PRECISION,
    maximum_magnitude DOUBLE PRECISION, average_depth_km DOUBLE PRECISION,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.earthquakes_daily_summary ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS public.earthquakes_hourly_summary (
    event_hour INTEGER PRIMARY KEY, total_events BIGINT, average_magnitude DOUBLE PRECISION,
    maximum_magnitude DOUBLE PRECISION, average_depth_km DOUBLE PRECISION,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.earthquakes_hourly_summary ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS public.earthquakes_region_summary (
    region TEXT PRIMARY KEY, total_events BIGINT, average_magnitude DOUBLE PRECISION,
    maximum_magnitude DOUBLE PRECISION, average_depth_km DOUBLE PRECISION,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.earthquakes_region_summary ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS public.pipeline_audit_log (
    run_id SERIAL PRIMARY KEY,
    window_start_utc TIMESTAMPTZ, window_end_utc TIMESTAMPTZ,
    raw_count INTEGER, clean_count INTEGER, rejected_count INTEGER,
    run_timestamp TIMESTAMPTZ DEFAULT NOW()
);
-- Samakan nama kolom lama dengan spesifikasi.
DO $$
DECLARE r TEXT[];
BEGIN
  FOREACH r SLICE 1 IN ARRAY ARRAY[['raw_records','raw_count'],['clean_records','clean_count'],['quarantined_records','rejected_count']] LOOP
    IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public'
               AND table_name='pipeline_audit_log' AND column_name=r[1]) THEN
      EXECUTE format('ALTER TABLE public.pipeline_audit_log RENAME COLUMN %I TO %I', r[1], r[2]);
    END IF;
  END LOOP;
END $$;
ALTER TABLE public.pipeline_audit_log
    ADD COLUMN IF NOT EXISTS execution_duration_sec DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS status TEXT;
ALTER TABLE public.earthquakes_clean ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pipeline_audit_log ENABLE ROW LEVEL SECURITY;
COMMIT;
