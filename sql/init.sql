-- ============================================================
# SQL Init Script - Cerebro Artificial Production Database
# ============================================================

-- Extensiones
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gin";

-- ============================================================
# TABLAS DE AUDITORÍA
-- ============================================================

CREATE TABLE IF NOT EXISTS audit_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_id UUID,
    username VARCHAR(255),
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(100),
    resource_id VARCHAR(255),
    details JSONB,
    ip_address INET,
    user_agent TEXT,
    success BOOLEAN DEFAULT true,
    error_message TEXT,
    duration_ms INTEGER
);

CREATE INDEX idx_audit_timestamp ON audit_log (timestamp DESC);
CREATE INDEX idx_audit_user ON audit_log (user_id, timestamp DESC);
CREATE INDEX idx_audit_resource ON audit_log (resource_type, resource_id, timestamp DESC);
CREATE INDEX idx_audit_action ON audit_log (action, timestamp DESC);
CREATE INDEX idx_audit_ip ON audit_log (ip_address, timestamp DESC);

-- ============================================================
# TABLAS DE USUARIOS Y RBAC
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username VARCHAR(100) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'viewer', -- admin, operator, viewer
    permissions JSONB DEFAULT '[]',
    is_active BOOLEAN DEFAULT true,
    last_login TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata JSONB DEFAULT '{}'
);

CREATE INDEX idx_users_email ON users (email);
CREATE INDEX idx_users_role ON users (role);

CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    last_activity TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_active BOOLEAN DEFAULT true
);

CREATE INDEX idx_sessions_user ON sessions (user_id, expires_at);
CREATE INDEX idx_sessions_token ON sessions (token_hash) WHERE is_active = true;

-- ============================================================
# TABLAS DE SCHEDULER
-- ============================================================

CREATE TABLE IF NOT EXISTS exam_series (
    test_type VARCHAR(50) PRIMARY KEY,
    frequency VARCHAR(20) NOT NULL DEFAULT 'biweekly',
    start_date TIMESTAMPTZ NOT NULL,
    end_date TIMESTAMPTZ,
    preferred_time TIME NOT NULL DEFAULT '09:00',
    duration_minutes INTEGER NOT NULL DEFAULT 120,
    active BOOLEAN DEFAULT true,
    last_exam_date TIMESTAMPTZ,
    next_exam_date TIMESTAMPTZ,
    exams_completed INTEGER DEFAULT 0,
    exams_scheduled UUID[] DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS scheduled_exams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    test_type VARCHAR(50) NOT NULL REFERENCES exam_series(test_type),
    scheduled_start TIMESTAMPTZ NOT NULL,
    scheduled_end TIMESTAMPTZ NOT NULL,
    frequency VARCHAR(20) NOT NULL DEFAULT 'biweekly',
    status VARCHAR(30) NOT NULL DEFAULT 'scheduled', -- scheduled, rescheduled, in_progress, completed, cancelled
    session_id UUID,
    result_id UUID,
    rescheduled_from UUID REFERENCES scheduled_exams(id),
    notifications JSONB DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_scheduled_exams_test_type ON scheduled_exams (test_type, scheduled_start);
CREATE INDEX idx_scheduled_exams_status ON scheduled_exams (status, scheduled_start);
CREATE INDEX idx_scheduled_exams_session ON scheduled_exams (session_id);

CREATE TABLE IF NOT EXISTS student_availability (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) UNIQUE NOT NULL,
    preferred_days INTEGER[] DEFAULT '{0,1,2,3,4}',
    preferred_time_start TIME DEFAULT '09:00',
    preferred_time_end TIME DEFAULT '18:00',
    blocked_dates DATE[] DEFAULT '{}',
    timezone VARCHAR(50) DEFAULT 'UTC',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS scheduler_notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    notification_type VARCHAR(50) NOT NULL,
    scheduled_for TIMESTAMPTZ NOT NULL,
    exam_session_id UUID REFERENCES scheduled_exams(id),
    message TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending', -- pending, sent, failed
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_scheduler_notifications_status ON scheduler_notifications (status, scheduled_for);

-- ============================================================
# TABLAS DE PAES
-- ============================================================

CREATE TABLE IF NOT EXISTS paes_questions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    test_type VARCHAR(50) NOT NULL,
    axis VARCHAR(100),
    subtopic VARCHAR(100),
    skill VARCHAR(100),
    difficulty_estimate DECIMAL(3,2),
    source_tier VARCHAR(10) DEFAULT 'F2',
    source_ref VARCHAR(255),
    question_text TEXT NOT NULL,
    options JSONB NOT NULL,
    correct_answer VARCHAR(10) NOT NULL,
    explanation TEXT,
    prerequisites UUID[] DEFAULT '{}',
    distractors_analysis JSONB,
    strategies JSONB,
    verified BOOLEAN DEFAULT false,
    bank_type VARCHAR(30) NOT NULL, -- training, validation, reserved
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    exposure_count INTEGER DEFAULT 0
);

CREATE INDEX idx_paes_bank ON paes_questions (bank_type, test_type);
CREATE INDEX idx_paes_subtopic ON paes_questions (subtopic, bank_type);
CREATE INDEX idx_paes_difficulty ON paes_questions (difficulty_estimate, bank_type);

CREATE TABLE IF NOT EXISTS paes_sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) NOT NULL,
    test_type VARCHAR(50) NOT NULL,
    mode VARCHAR(30) NOT NULL, -- bot, simulated, real
    num_questions INTEGER NOT NULL,
    questions UUID[] NOT NULL,
    answers JSONB,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    score DECIMAL(5,2),
    status VARCHAR(30) DEFAULT 'in_progress',
    genotype VARCHAR(100),
    activities JSONB,
    evidence JSONB,
    result JSONB,
    closure_criterion VARCHAR(100),
    metadata JSONB
);

CREATE INDEX idx_paes_brain ON paes_sessions (brain_id, started_at DESC);
CREATE INDEX idx_paes_test ON paes_sessions (test_type, status);

CREATE TABLE IF NOT EXISTS paes_evaluations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES paes_sessions(id) ON DELETE CASCADE,
    test_type VARCHAR(50) NOT NULL,
    questions UUID[] NOT NULL,
    answers JSONB NOT NULL,
    scores JSONB,
    conditions JSONB,
    conversion_scale VARCHAR(50),
    estimated_score DECIMAL(5,2),
    uncertainty DECIMAL(5,4),
    exam_version VARCHAR(50),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
# TABLAS DE MEMORIA (Persistencia completa)
-- ============================================================

CREATE TABLE IF NOT EXISTS episodic_memory (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) NOT NULL,
    episode_type VARCHAR(50) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    subject VARCHAR(100),
    topic VARCHAR(255),
    content JSONB NOT NULL,
    outcome VARCHAR(50),
    duration_ms INTEGER,
    help_level INTEGER DEFAULT 0,
    retention_score DECIMAL(3,2) DEFAULT 1.0,
    last_reviewed TIMESTAMPTZ,
    review_count INTEGER DEFAULT 0,
    metadata JSONB DEFAULT '{}'
);

CREATE INDEX idx_episodic_brain ON episodic_memory (brain_id, timestamp DESC);
CREATE INDEX idx_episodic_subject ON episodic_memory (brain_id, subject, timestamp DESC);
CREATE INDEX idx_episodic_topic ON episodic_memory (brain_id, topic, timestamp DESC);

CREATE TABLE IF NOT EXISTS semantic_memory (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) NOT NULL,
    concept_id VARCHAR(100) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    subject VARCHAR(100),
    attributes JSONB DEFAULT '{}',
    relationships JSONB DEFAULT '{}',
    confidence DECIMAL(3,2) DEFAULT 1.0,
    source_refs JSONB DEFAULT '[]',
    version INTEGER DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(brain_id, concept_id)
);

CREATE INDEX idx_semantic_brain ON semantic_memory (brain_id, subject);
CREATE INDEX idx_semantic_name ON semantic_memory (brain_id, name);

CREATE TABLE IF NOT EXISTS procedural_memory (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) NOT NULL,
    proc_id VARCHAR(100) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    subject VARCHAR(100),
    skill_tags TEXT[] DEFAULT '{}',
    steps JSONB NOT NULL DEFAULT '[]',
    preconditions TEXT[] DEFAULT '{}',
    postconditions TEXT[] DEFAULT '{}',
    applicability JSONB DEFAULT '{}',
    success_rate DECIMAL(5,4) DEFAULT 0.0,
    usage_count INTEGER DEFAULT 0,
    avg_duration_ms DECIMAL(10,2) DEFAULT 0.0,
    source VARCHAR(50) DEFAULT 'learned',
    version INTEGER DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(brain_id, proc_id)
);

CREATE INDEX idx_procedural_brain ON procedural_memory (brain_id, subject);
CREATE INDEX idx_procedural_skill ON procedural_memory (brain_id, skill_tags);

-- ============================================================
# TABLAS GENÉTICAS
-- ============================================================

CREATE TABLE IF NOT EXISTS genes (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) NOT NULL,
    gene_id VARCHAR(100) NOT NULL,
    gene_type VARCHAR(50) NOT NULL,
    name VARCHAR(255),
    family_ids UUID[] DEFAULT '{}',
    activation_rules JSONB DEFAULT '{}',
    cooperation_rules JSONB DEFAULT '{}',
    parameters JSONB DEFAULT '{}',
    version INTEGER DEFAULT 1,
    parent_gene_id UUID,
    generation INTEGER DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metrics JSONB DEFAULT '{}',
    evidence_refs UUID[] DEFAULT '{}',
    compatibility JSONB DEFAULT '{}',
    cost_estimate DECIMAL(10,4) DEFAULT 0.0,
    content_hash VARCHAR(64) NOT NULL,
    status VARCHAR(30) DEFAULT 'candidate',
    UNIQUE(brain_id, gene_id)
);

CREATE INDEX idx_genes_brain ON genes (brain_id, status);
CREATE INDEX idx_genes_family ON genes (brain_id, family_ids);

CREATE TABLE IF NOT EXISTS generations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) NOT NULL,
    generation_id VARCHAR(100) NOT NULL,
    gene_id UUID NOT NULL REFERENCES genes(id),
    gene_version INTEGER NOT NULL,
    status VARCHAR(30) NOT NULL,
    validated_at TIMESTAMPTZ,
    promoted_at TIMESTAMPTZ,
    deprecated_at TIMESTAMPTZ,
    metrics JSONB DEFAULT '{}',
    evidence_refs UUID[] DEFAULT '{}',
    test_results JSONB DEFAULT '{}',
    rollback_info JSONB DEFAULT '{}'
);

CREATE INDEX idx_generations_brain ON generations (brain_id, status);
CREATE INDEX idx_generations_gene ON generations (gene_id, status);

CREATE TABLE IF NOT EXISTS families (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    brain_id VARCHAR(100) NOT NULL,
    family_id VARCHAR(100) NOT NULL,
    name VARCHAR(255),
    class_ids UUID[] DEFAULT '{}',
    subclass_ids UUID[] DEFAULT '{}',
    activation_rules JSONB DEFAULT '{}',
    cooperation_protocol VARCHAR(100),
    version INTEGER DEFAULT 1,
    content_hash VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(brain_id, family_id)
);

-- ============================================================
# TABLAS DE MÉTRICAS Y SLO
-- ============================================================

CREATE TABLE IF NOT EXISTS slo_definitions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    service VARCHAR(100) NOT NULL,
    sli_type VARCHAR(50) NOT NULL, -- latency, availability, throughput, error_rate
    target DECIMAL(5,4) NOT NULL,
    window VARCHAR(20) NOT NULL, -- 1h, 6h, 24h, 7d, 30d
    comparison VARCHAR(10) NOT NULL, -- gte, lte
    labels JSONB DEFAULT '{}',
    enabled BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS slo_measurements (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    slo_id UUID NOT NULL REFERENCES slo_definitions(id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL,
    value DECIMAL(10,4) NOT NULL,
    target DECIMAL(5,4) NOT NULL,
    met BOOLEAN NOT NULL,
    metadata JSONB DEFAULT '{}'
);

CREATE INDEX idx_slo_measurements_time ON slo_measurements (slo_id, timestamp DESC);

CREATE TABLE IF NOT EXISTS error_budgets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    slo_id UUID NOT NULL REFERENCES slo_definitions(id) ON DELETE CASCADE,
    window VARCHAR(20) NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    window_end TIMESTAMPTZ NOT NULL,
    budget_total DECIMAL(10,6) NOT NULL,
    budget_consumed DECIMAL(10,6) NOT NULL,
    budget_remaining DECIMAL(10,6) NOT NULL,
    burn_rate_1h DECIMAL(10,2),
    burn_rate_6h DECIMAL(10,2),
    burn_rate_24h DECIMAL(10,2),
    is_burning BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
# TABLAS DE ALERTAS E INCIDENTES
-- ============================================================

CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    severity VARCHAR(20) NOT NULL, -- critical, high, medium, low, info
    status VARCHAR(30) NOT NULL DEFAULT 'firing', -- firing, acknowledged, resolved
    message TEXT NOT NULL,
    description TEXT,
    source VARCHAR(100),
    slo_name VARCHAR(100),
    labels JSONB DEFAULT '{}',
    annotations JSONB DEFAULT '{}',
    starts_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ends_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    acknowledged_by UUID REFERENCES users(id),
    silenced_until TIMESTAMPTZ,
    runbook_url TEXT,
    generator_url TEXT,
    fingerprint VARCHAR(64) NOT NULL
);

CREATE INDEX idx_alerts_status ON alerts (status, severity, starts_at DESC);
CREATE INDEX idx_alerts_fingerprint ON alerts (fingerprint, status);

CREATE TABLE IF NOT EXISTS incidents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    severity VARCHAR(20) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'open', -- open, investigating, mitigated, resolved, closed
    alert_ids UUID[] DEFAULT '{}',
    assignee UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ,
    closed_at TIMESTAMPTZ,
    postmortem TEXT,
    timeline JSONB DEFAULT '[]'
);

CREATE INDEX idx_incidents_status ON incidents (status, severity, created_at DESC);
CREATE INDEX idx_incidents_assignee ON incidents (assignee, status);

-- ============================================================
# TABLAS DE RUNBOOKS
-- ============================================================

CREATE TABLE IF NOT EXISTS runbooks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT NOT NULL,
    version VARCHAR(20) DEFAULT '1.0',
    category VARCHAR(50),
    triggers JSONB DEFAULT '[]',
    steps JSONB NOT NULL DEFAULT '[]',
    parameters JSONB DEFAULT '{}',
    required_permissions TEXT[] DEFAULT '{}',
    timeout_seconds INTEGER DEFAULT 3600,
    enabled BOOLEAN DEFAULT true,
    created_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS runbook_executions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    runbook_id UUID NOT NULL REFERENCES runbooks(id),
    trigger_data JSONB,
    status VARCHAR(30) NOT NULL DEFAULT 'running',
    current_step INTEGER DEFAULT 0,
    steps_results JSONB DEFAULT '[]',
    started_by UUID REFERENCES users(id),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    error_message TEXT
);

-- ============================================================
# FUNCIONES Y TRIGGERS
-- ============================================================

-- Función para actualizar updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Triggers para updated_at
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_exam_series_updated_at BEFORE UPDATE ON exam_series
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_scheduled_exams_updated_at BEFORE UPDATE ON scheduled_exams
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_student_availability_updated_at BEFORE UPDATE ON student_availability
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_slo_definitions_updated_at BEFORE UPDATE ON slo_definitions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_incidents_updated_at BEFORE UPDATE ON incidents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_runbooks_updated_at BEFORE UPDATE ON runbooks
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Función para limpiar sesiones expiradas
CREATE OR REPLACE FUNCTION cleanup_expired_sessions()
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM sessions WHERE expires_at < NOW() AND is_active = false;
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ language 'plpgsql';

-- Función para estadísticas de auditoría
CREATE OR REPLACE FUNCTION get_audit_stats(p_days INTEGER DEFAULT 7)
RETURNS TABLE (
    action VARCHAR(100),
    count BIGINT,
    success_count BIGINT,
    failure_count BIGINT
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        al.action,
        COUNT(*) as count,
        COUNT(*) FILTER (WHERE al.success = true) as success_count,
        COUNT(*) FILTER (WHERE al.success = false) as failure_count
    FROM audit_log al
    WHERE al.timestamp >= NOW() - (p_days || ' days')::INTERVAL
    GROUP BY al.action
    ORDER BY count DESC;
END;
$$ language 'plpgsql';

-- ============================================================
# DATOS INICIALES
-- ============================================================

-- Usuario admin por defecto (password: admin123 - CAMBIAR EN PRODUCCIÓN)
INSERT INTO users (username, email, password_hash, role, permissions)
VALUES (
    'admin',
    'admin@cerebro.local',
    '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewdBPj/RK.PZvO.S', -- bcrypt hash de 'admin123'
    'admin',
    '["cluster:view", "cluster:manage", "node:view", "node:manage", "cerebro:view", "cerebro:deploy", "cerebro:scale", "cerebro:rollback", "cerebro:logs", "paes:view", "paes:manage", "metrics:view", "logs:view", "traces:view", "alerts:view", "alerts:manage", "runbook:view", "runbook:execute", "incident:view", "incident:manage", "netbird:view", "netbird:manage", "user:manage", "role:manage", "audit:view", "settings:manage"]'
)
ON CONFLICT (username) DO NOTHING;

-- SLOs por defecto
INSERT INTO slo_definitions (name, description, service, sli_type, target, window, comparison, labels)
VALUES
    ('cerebro_availability', 'Disponibilidad del motor Cerebro', 'cerebro', 'availability', 0.999, '24h', 'gte', '{"component": "engine"}'),
    ('cerebro_latency_p99', 'Latencia P99 del motor Cerebro', 'cerebro', 'latency', 0.5, '24h', 'lte', '{"component": "engine", "quantile": "0.99"}'),
    ('api_availability', 'Disponibilidad de la API REST', 'cerebro-api', 'availability', 0.9995, '24h', 'gte', '{"component": "api"}'),
    ('api_latency_p95', 'Latencia P95 de la API', 'cerebro-api', 'latency', 0.2, '24h', 'lte', '{"component": "api", "quantile": "0.95"}'),
    ('scheduler_reliability', 'Confiabilidad del scheduler biweekly', 'cerebro-scheduler', 'availability', 0.9999, '7d', 'gte', '{"component": "scheduler"}')
ON CONFLICT (name) DO NOTHING;

-- Runbooks por defecto
INSERT INTO runbooks (name, description, category, steps, required_permissions)
VALUES
    ('cerebro_restart', 'Reiniciar motor Cerebro de forma segura', 'operations',
     '[{"step": 1, "action": "check_health", "description": "Verificar health endpoint"}, {"step": 2, "action": "drain_requests", "description": "Drenar peticiones en curso"}, {"step": 3, "action": "restart", "description": "Reiniciar contenedor"}, {"step": 4, "action": "verify_startup", "description": "Verificar inicio correcto"}]',
     '["cerebro:manage"]'),
    ('scale_cerebro', 'Escalar réplicas de Cerebro', 'operations',
     '[{"step": 1, "action": "validate_resources", "description": "Verificar recursos disponibles"}, {"step": 2, "action": "scale_deployment", "description": "Escalar deployment K8s"}, {"step": 3, "action": "verify_readiness", "description": "Verificar que pods estén ready"}]',
     '["cerebro:scale"]'),
    ('etcd_backup', 'Backup manual de etcd', 'maintenance',
     '[{"step": 1, "action": "snapshot_etcd", "description": "Crear snapshot etcd"}, {"step": 2, "action": "verify_snapshot", "description": "Verificar integridad snapshot"}, {"step": 3, "action": "upload_backup", "description": "Subir a almacenamiento remoto"}]',
     '["cluster:manage"]'),
    ('netbird_reconnect', 'Reconectar nodo a mesh NetBird', 'network',
     '[{"step": 1, "action": "check_status", "description": "Verificar estado NetBird"}, {"step": 2, "action": "restart_daemon", "description": "Reiniciar daemon NetBird"}, {"step": 3, "action": "verify_mesh", "description": "Verificar conectividad mesh"}]',
     '["netbird:manage"]')
ON CONFLICT (name) DO NOTHING;

-- ============================================================
# PERMISOS
-- ============================================================

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO cerebro;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO cerebro;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO cerebro;

-- ============================================================
# VISTAS ÚTILES
-- ============================================================

CREATE OR REPLACE VIEW v_active_alerts AS
SELECT * FROM alerts WHERE status = 'firing' ORDER BY severity DESC, starts_at DESC;

CREATE OR REPLACE VIEW v_open_incidents AS
SELECT * FROM incidents WHERE status IN ('open', 'investigating', 'mitigated') ORDER BY severity DESC, created_at DESC;

CREATE OR REPLACE VIEW v_upcoming_exams AS
SELECT se.*, es.preferred_time, es.duration_minutes
FROM scheduled_exams se
JOIN exam_series es ON se.test_type = es.test_type
WHERE se.status IN ('scheduled', 'rescheduled') AND se.scheduled_start > NOW()
ORDER BY se.scheduled_start ASC;

CREATE OR REPLACE VIEW v_slo_status AS
SELECT
    sd.name,
    sd.target,
    sd.window,
    COALESCE(
        (SELECT COUNT(*)::DECIMAL / NULLIF(COUNT(*), 0)
         FROM slo_measurements sm
         WHERE sm.slo_id = sd.id
         AND sm.timestamp >= NOW() - (sd.window || ' hours')::INTERVAL
         AND sm.met = true), 0) as current_sli,
    sd.enabled
FROM slo_definitions sd
WHERE sd.enabled = true;

-- ============================================================
# FIN
-- ============================================================

\echo 'Database schema initialized successfully!'