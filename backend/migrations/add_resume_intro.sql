-- migrations/add_resume_intro.sql
-- 目的：给 jd_positions 加"请求简历话术"字段
--   - resume_request_intro: TEXT 存最终发送的话术全文（占位符已替换）
--   - resume_intro_customized: TINYINT(1) 标识是否已被用户自定义（0=默认，1=自定义）
--
-- 幂等：用存储过程 + information_schema 判断列是否存在
-- 兼容：MySQL 5.7 / 8.0（不用 MariaDB 的 IF NOT EXISTS，也不用 PREPARE ALTER）
--
-- ⚠️ 如果你的 GUI 客户端（MySQL Workbench）报 delimiter 相关的错误，
--    请一次性运行整个脚本（Ctrl+Shift+Enter），不要单条选中执行。

-- 强制本连接使用 utf8mb4 字符集，避免 Windows 命令行默认 GBK 与 DB utf8mb4 混合导致
-- CONCAT / WHERE 中的中文字符串报 "Illegal mix of collations" 错误
SET NAMES utf8mb4;

DROP PROCEDURE IF EXISTS _add_resume_intro_columns;

DELIMITER $$

CREATE PROCEDURE _add_resume_intro_columns()
BEGIN
    -- 1. 添加 resume_request_intro 列（若不存在）
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'jd_positions'
          AND column_name = 'resume_request_intro'
    ) THEN
        ALTER TABLE jd_positions
            ADD COLUMN resume_request_intro TEXT NULL COMMENT '请求简历话术全文（已完成占位符替换）'
            AFTER interview_schedule;
    END IF;

    -- 2. 添加 resume_intro_customized 列（若不存在）
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'jd_positions'
          AND column_name = 'resume_intro_customized'
    ) THEN
        ALTER TABLE jd_positions
            ADD COLUMN resume_intro_customized TINYINT(1) NOT NULL DEFAULT 0 COMMENT '话术是否已自定义（0=默认模板，1=用户改过）'
            AFTER resume_request_intro;
    END IF;
END$$

DELIMITER ;

CALL _add_resume_intro_columns();
DROP PROCEDURE _add_resume_intro_columns;

-- 3. 回填已存在岗位的默认话术（仅在字段为 NULL 时填充，避免覆盖已存在数据）
UPDATE jd_positions
SET resume_request_intro = CONCAT('您好！感谢您对', title, '岗位的关注，麻烦您发一份简历（pdf格式），我这边帮您评估一下～')
WHERE resume_request_intro IS NULL;
