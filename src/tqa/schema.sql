CREATE TABLE IF NOT EXISTS suppliers (
    id   serial PRIMARY KEY,
    name text NOT NULL UNIQUE
);

-- source of truth for prices; the vector index only finds offer_ids
CREATE TABLE IF NOT EXISTS offers (
    offer_id            text PRIMARY KEY,
    supplier_id         integer NOT NULL REFERENCES suppliers(id),
    destination         text NOT NULL,
    country             text NOT NULL,
    kind                text NOT NULL,
    name                text NOT NULL,
    description         text NOT NULL,
    season              text NOT NULL,
    valid_months        text NOT NULL,
    min_nights          integer NOT NULL CHECK (min_nights >= 0),
    net_price_eur_pp    numeric(10, 2) NOT NULL CHECK (net_price_eur_pp >= 0),
    price_unit          text NOT NULL,
    availability_source text NOT NULL,
    notes               text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS offers_destination_idx ON offers (destination);

CREATE TABLE IF NOT EXISTS quotes (
    id         serial PRIMARY KEY,
    email_id   text NOT NULL,
    status     text NOT NULL DEFAULT 'draft'
               CHECK (status IN ('draft', 'approved', 'sent', 'rejected')),
    request    jsonb,
    lines      jsonb,
    created_at timestamptz NOT NULL DEFAULT now()  -- instants in UTC-aware timestamptz
);

-- one row per workflow run. No email text here: traces are not a second copy of customer data
CREATE TABLE IF NOT EXISTS runs (
    id            serial PRIMARY KEY,
    source        text NOT NULL,          -- eval | graph | fetch
    case_id       text NOT NULL,
    status        text NOT NULL,
    model         text NOT NULL,
    input_tokens  integer NOT NULL,
    output_tokens integer NOT NULL,
    latency_ms    integer NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- filled only when TQA_TRACE_CONTENT=1 (test accounts): what went in and what came out
ALTER TABLE runs ADD COLUMN IF NOT EXISTS input  text;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS output jsonb;
