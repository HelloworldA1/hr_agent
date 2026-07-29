-- 初始化所有主表（首次部署执行）

-- 候选人表
CREATE TABLE IF NOT EXISTS candidates (
    id VARCHAR(36) PRIMARY KEY,
    boss_chat_name VARCHAR(100) NOT NULL,
    name VARCHAR(100) DEFAULT NULL,
    position_name VARCHAR(200) DEFAULT NULL,
    position_id VARCHAR(100) DEFAULT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'resume_unrequest',
    greeting_text TEXT DEFAULT NULL,
    chat_history_path VARCHAR(500) DEFAULT NULL,
    phone VARCHAR(50) DEFAULT NULL,
    resume_path VARCHAR(500) DEFAULT NULL,
    resume_data JSON DEFAULT NULL,
    match_score FLOAT DEFAULT NULL,
    match_report_path VARCHAR(500) DEFAULT NULL,
    recommendation VARCHAR(10) DEFAULT NULL,
    approval_decision VARCHAR(50) DEFAULT NULL,
    approval_notes TEXT DEFAULT NULL,
    schedule_message TEXT DEFAULT NULL,
    schedule_dialog_history JSON DEFAULT NULL,
    schedule_last_sent_at DATETIME DEFAULT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_status (status),
    INDEX idx_boss_chat_name (boss_chat_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 岗位表
CREATE TABLE IF NOT EXISTS jd_positions (
    id VARCHAR(100) PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    department VARCHAR(100) DEFAULT NULL,
    location VARCHAR(100) DEFAULT NULL,
    salary_range VARCHAR(100) DEFAULT NULL,
    education_req VARCHAR(50) DEFAULT NULL,
    min_experience FLOAT DEFAULT NULL,
    max_experience FLOAT DEFAULT NULL,
    required_skills JSON DEFAULT NULL,
    preferred_skills JSON DEFAULT NULL,
    description TEXT DEFAULT NULL,
    hr_name VARCHAR(100) DEFAULT NULL,
    auto_schedule_interview TINYINT(1) NOT NULL DEFAULT 0,
    interview_schedule JSON DEFAULT NULL,
    resume_request_intro TEXT DEFAULT NULL COMMENT '请求简历话术全文（已完成占位符替换）',
    resume_intro_customized TINYINT(1) NOT NULL DEFAULT 0 COMMENT '话术是否已自定义（0=默认模板，1=用户改过）',
    auto_reject_low_score TINYINT(1) NOT NULL DEFAULT 1,
    interview_mode ENUM('offline','online') NOT NULL DEFAULT 'offline' COMMENT '面试形式：offline=线下 / online=线上',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 面试官表
CREATE TABLE IF NOT EXISTS interviewers (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    title VARCHAR(100) DEFAULT NULL,
    department VARCHAR(100) DEFAULT NULL,
    color VARCHAR(20) DEFAULT '#2563EB',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 面试官可用时段表
CREATE TABLE IF NOT EXISTS interviewer_availability (
    id VARCHAR(36) PRIMARY KEY,
    interviewer_id VARCHAR(36) NOT NULL,
    date DATE NOT NULL,
    start_time VARCHAR(10) NOT NULL,
    end_time VARCHAR(10) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_interviewer_date (interviewer_id, date),
    FOREIGN KEY (interviewer_id) REFERENCES interviewers(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 面试预约表
CREATE TABLE IF NOT EXISTS interview_slots (
    id VARCHAR(36) PRIMARY KEY,
    candidate_id VARCHAR(36) NOT NULL,
    interviewer_id VARCHAR(36) NOT NULL,
    date DATE NOT NULL,
    start_time VARCHAR(10) NOT NULL,
    end_time VARCHAR(10) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    notes TEXT DEFAULT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_interviewer_date (interviewer_id, date),
    INDEX idx_candidate (candidate_id),
    FOREIGN KEY (candidate_id) REFERENCES candidates(id),
    FOREIGN KEY (interviewer_id) REFERENCES interviewers(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 全局设置表
CREATE TABLE IF NOT EXISTS app_settings (
    `key` VARCHAR(64) PRIMARY KEY,
    `value` TEXT NOT NULL,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

INSERT IGNORE INTO app_settings (`key`, `value`) VALUES ('recommend_enabled', '1');
