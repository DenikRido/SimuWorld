CREATE TABLE IF NOT EXISTS public.customer_simulations (
    run_id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    decision jsonb NOT NULL,
    profiles jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    results jsonb
);

CREATE TABLE IF NOT EXISTS public.customer_events (
    run_id uuid NOT NULL REFERENCES public.customer_simulations,
    environment text NOT NULL CHECK (environment IN ('baseline', 'simulation')),
    segment text NOT NULL,
    start_day integer NOT NULL CHECK (start_day > 0),
    end_day integer NOT NULL CHECK (end_day BETWEEN start_day AND start_day + 6),
    tools jsonb NOT NULL,
    action jsonb NOT NULL,
    outcome jsonb NOT NULL,
    PRIMARY KEY (run_id, environment, segment, start_day)
);
