-- migrations/add_interview_mode.sql
-- 目的：给 jd_positions 加"面试形式"字段
--   - interview_mode: ENUM('offline','online') 线下/线上，默认 offline
--
-- 幂等：用存储过程 + information_schema 判断列是否存在
-- 兼容：MySQL 5.7 / 8.0（不用 MariaDB 的 IF NOT EXISTS，也不用 PREPARE ALTER）
--
-- ⚠️ 如果你的 GUI 客户端（MySQL Workbench）报 delimiter 相关的错误，
--    请一次性运行整个脚本（Ctrl+Shift+Enter），不要单条选中执行。

SET NAMES utf8mb4;

DROP PROCEDURE IF EXISTS _add_interview_mode_column;

DELIMITER $$

CREATE PROCEDURE _add_interview_mode_column()
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = 'jd_positions'
          AND column_name = 'interview_mode'
    ) THEN
        ALTER TABLE jd_positions
            ADD COLUMN interview_mode ENUM('offline','online') NOT NULL DEFAULT 'offline'
            COMMENT '面试形式：offline=线下 / online=线上，需与 BOSS 面试卡片顶部单选一致'
            AFTER auto_reject_low_score;
    END IF;
END$$

DELIMITER ;

CALL _add_interview_mode_column();
DROP PROCEDURE _add_interview_mode_column;

-- 回填：已存在岗位统一默认为线下（用户可在前端逐一修改）
UPDATE jd_positions SET interview_mode = 'offline' WHERE interview_mode IS NULL OR interview_mode = '';
