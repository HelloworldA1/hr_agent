-- 021: 自动约面字段
ALTER TABLE candidates ADD COLUMN schedule_message TEXT DEFAULT NULL;
ALTER TABLE candidates ADD COLUMN schedule_dialog_history JSON DEFAULT NULL;
ALTER TABLE candidates ADD COLUMN schedule_last_sent_at DATETIME DEFAULT NULL;
