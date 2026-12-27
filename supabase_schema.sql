-- Jalankan di SQL Editor Supabase sebelum sel 5.
BEGIN;

CREATE TABLE IF NOT EXISTS public.earthquakes_clean (
    id TEXT PRIMARY KEY,
    magnitude DOUBLE PRECISION NOT NULL CHECK (magnitude >= 0),
    magnitude_category TEXT CHECK (magnitude_category IN ('Minor','Light','Moderate','Strong')),
    place TEXT,
    event_time TIMESTAMPTZ,
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    depth_km DOUBLE PRECISION,
    depth_category TEXT CHECK (depth_category IN ('Shallow','Intermediate','Deep')),
    magnitude_type TEXT,
    alert TEXT,
    tsunami INTEGER,
    significance INTEGER,
    event_type TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS earthquakes_event_time_idx
    ON public.earthquakes_clean (event_time DESC);

-- Ringkasan mencakup periode proses terakhir yang berhasil.
CREATE TABLE IF NOT EXISTS public.earthquakes_summary (
    magnitude_category TEXT PRIMARY KEY CHECK (magnitude_category IN ('Minor','Light','Moderate','Strong')),
    total_events BIGINT,
    average_magnitude DOUBLE PRECISION,
    maximum_magnitude DOUBLE PRECISION,
    average_depth_km DOUBLE PRECISION,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.earthquakes_depth_summary (
    depth_category TEXT PRIMARY KEY CHECK (depth_category IN ('Shallow','Intermediate','Deep')),
    total_events BIGINT,
    average_magnitude DOUBLE PRECISION,
    maximum_magnitude DOUBLE PRECISION,
    average_depth_km DOUBLE PRECISION,
    generated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.pipeline_audit_log (
    run_id SERIAL PRIMARY KEY,
    window_start_utc TIMESTAMPTZ,
    window_end_utc TIMESTAMPTZ,
    raw_records INTEGER,
    clean_records INTEGER,
    quarantined_records INTEGER,
    run_timestamp TIMESTAMPTZ DEFAULT NOW()
);

-- Koneksi langsung melalui pooler. Tidak membuka akses lewat API publik.
ALTER TABLE public.earthquakes_clean ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.earthquakes_summary ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.earthquakes_depth_summary ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pipeline_audit_log ENABLE ROW LEVEL SECURITY;

COMMIT;
