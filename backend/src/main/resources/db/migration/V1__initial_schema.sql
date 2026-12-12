CREATE TABLE IF NOT EXISTS users (
    id BIGINT NOT NULL AUTO_INCREMENT,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password VARCHAR(255) NOT NULL,
    department VARCHAR(255),
    phone VARCHAR(255),
    employee_id VARCHAR(255),
    role VARCHAR(255) NOT NULL,
    created_at DATETIME(6),
    PRIMARY KEY (id),
    CONSTRAINT uk_users_email UNIQUE (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS projects (
    id BIGINT NOT NULL AUTO_INCREMENT,
    project_name VARCHAR(255) NOT NULL,
    department VARCHAR(255),
    project_type VARCHAR(255),
    zone VARCHAR(255),
    latitude FLOAT(53),
    longitude FLOAT(53),
    budget_lakhs FLOAT(53),
    duration_days INTEGER,
    traffic_density INTEGER,
    weather_risk INTEGER,
    utility_dependency INTEGER,
    population_density INTEGER,
    critical_infrastructure INTEGER,
    citizen_impact INTEGER,
    resource_requirement INTEGER,
    contractor_availability INTEGER,
    status VARCHAR(255) NOT NULL,
    created_by VARCHAR(255),
    sanctioned_by VARCHAR(255),
    sanction_remark VARCHAR(255),
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS predictions (
    id BIGINT NOT NULL AUTO_INCREMENT,
    project_id BIGINT NOT NULL,
    conflict_probability FLOAT(53),
    conflict_prediction VARCHAR(255),
    priority_prediction VARCHAR(255),
    prediction_time DATETIME(6),
    PRIMARY KEY (id),
    CONSTRAINT uk_predictions_project UNIQUE (project_id),
    CONSTRAINT fk_predictions_project FOREIGN KEY (project_id) REFERENCES projects (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS complaints (
    id BIGINT NOT NULL AUTO_INCREMENT,
    user_id BIGINT,
    user_name VARCHAR(255),
    category VARCHAR(255) NOT NULL,
    description VARCHAR(1000),
    zone VARCHAR(255),
    address VARCHAR(255),
    phone VARCHAR(255),
    image_url VARCHAR(255),
    latitude FLOAT(53),
    longitude FLOAT(53),
    status VARCHAR(255) NOT NULL,
    progress INTEGER,
    assigned_officer VARCHAR(255),
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS alerts (
    id BIGINT NOT NULL AUTO_INCREMENT,
    type VARCHAR(255) NOT NULL,
    title VARCHAR(255) NOT NULL,
    description VARCHAR(1000),
    active BIT(1),
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS notifications (
    id BIGINT NOT NULL AUTO_INCREMENT,
    recipient_role VARCHAR(255),
    recipient_user_id BIGINT,
    title VARCHAR(255) NOT NULL,
    message VARCHAR(1000) NOT NULL,
    type VARCHAR(255),
    is_read BIT(1) NOT NULL DEFAULT 0,
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGINT NOT NULL AUTO_INCREMENT,
    user_email VARCHAR(255) NOT NULL,
    role VARCHAR(255) NOT NULL,
    action VARCHAR(255) NOT NULL,
    details VARCHAR(1000),
    ip_address VARCHAR(255),
    timestamp DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS media_verification (
    verification_id BINARY(16) NOT NULL,
    complaint_id BIGINT,
    file_name VARCHAR(255),
    media_type VARCHAR(255),
    authenticity_score INTEGER,
    verification_status VARCHAR(255),
    detection_reason TEXT,
    uploaded_time DATETIME(6),
    PRIMARY KEY (verification_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS project_weather_risk (
    id BIGINT NOT NULL AUTO_INCREMENT,
    project_id BIGINT NOT NULL,
    forecast_date DATETIME(6),
    workability_score INTEGER,
    risk_level VARCHAR(255),
    recommended_action VARCHAR(255),
    delay_hours INTEGER,
    weather_summary VARCHAR(500),
    risk_reasons VARCHAR(1000),
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS project_dependencies (
    id BIGINT NOT NULL AUTO_INCREMENT,
    project_id BIGINT NOT NULL,
    depends_on_project_id BIGINT NOT NULL,
    dependency_type VARCHAR(32),
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS recommendations (
    id BIGINT NOT NULL AUTO_INCREMENT,
    project_id BIGINT NOT NULL,
    issue VARCHAR(500) NOT NULL,
    reason VARCHAR(1000) NOT NULL,
    action VARCHAR(500) NOT NULL,
    benefit VARCHAR(500) NOT NULL,
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ai_predictions (
    id BIGINT NOT NULL AUTO_INCREMENT,
    project_id BIGINT NOT NULL,
    type VARCHAR(255) NOT NULL,
    score FLOAT(53) NOT NULL,
    created_at DATETIME(6),
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
