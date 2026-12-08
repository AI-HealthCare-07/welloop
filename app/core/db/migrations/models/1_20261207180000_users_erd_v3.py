from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


# ERD v3.0 users·consents 정합. 기존 행을 보존하도록 컬럼은 이름만 바꾼다.
# 이름·전화번호는 수집하지 않으므로(SR-002) 삭제, is_admin → role, is_active → status(비활성은 WITHDRAWN + withdrawn_at = 마이그레이션 시각). last_login은 값 보존을 위해 last_login_at으로 이름만 바꾼다.
# MySQL DDL은 자동 커밋되므로, 중복 이메일로 실패해도 테이블이 그대로 남도록 고유 인덱스를 먼저 건다.
async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `users` ADD UNIQUE INDEX `email` (`email`);
ALTER TABLE `users`
    RENAME COLUMN `id` TO `user_id`,
    RENAME COLUMN `hashed_password` TO `password`,
    RENAME COLUMN `birthday` TO `birth_date`,
    RENAME COLUMN `gender` TO `sex`,
    RENAME COLUMN `last_login` TO `last_login_at`;
ALTER TABLE `users`
    MODIFY COLUMN `sex` VARCHAR(6) NOT NULL COMMENT 'FEMALE: FEMALE\nMALE: MALE',
    ADD `role` VARCHAR(5) NOT NULL COMMENT 'USER: USER\nADMIN: ADMIN' DEFAULT 'USER',
    ADD `status` VARCHAR(10) NOT NULL COMMENT 'ACTIVE: ACTIVE\nRESTRICTED: RESTRICTED\nWITHDRAWN: WITHDRAWN' DEFAULT 'ACTIVE',
    ADD `failed_login_count` INT NOT NULL DEFAULT 0,
    ADD `locked_until` DATETIME(6),
    ADD `withdrawn_at` DATETIME(6);
UPDATE `users` SET `role` = IF(`is_admin`, 'ADMIN', 'USER'), `status` = IF(`is_active`, 'ACTIVE', 'WITHDRAWN'), `withdrawn_at` = IF(`is_active`, NULL, CURRENT_TIMESTAMP(6));
ALTER TABLE `users`
    DROP COLUMN `name`,
    DROP COLUMN `phone_number`,
    DROP COLUMN `is_active`,
    DROP COLUMN `is_admin`;
CREATE TABLE IF NOT EXISTS `consents` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `consent_type` VARCHAR(17) NOT NULL COMMENT 'PRIVACY_GENERAL: PRIVACY_GENERAL\nHEALTH_DATA: HEALTH_DATA\nIMAGE_PROCESSING: IMAGE_PROCESSING\nPUSH_NOTIFICATION: PUSH_NOTIFICATION\nEXTERNAL_AI: EXTERNAL_AI',
    `document_version` VARCHAR(20) NOT NULL,
    `agreed` BOOL NOT NULL,
    `agreed_at` DATETIME(6) NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_consents_users_0f2a4540` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_consents_user_id_bd1be8` (`user_id`, `consent_type`, `agreed_at`)
) CHARACTER SET utf8mb4;"""


# 되돌릴 때 이름·전화번호는 복구할 값이 없어 빈 문자열로 채운다.
async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `consents`;
ALTER TABLE `users`
    DROP INDEX `email`,
    ADD `name` VARCHAR(20) NOT NULL DEFAULT '',
    ADD `phone_number` VARCHAR(11) NOT NULL DEFAULT '',
    ADD `is_active` BOOL NOT NULL DEFAULT 1,
    ADD `is_admin` BOOL NOT NULL DEFAULT 0;
UPDATE `users` SET `is_admin` = (`role` = 'ADMIN'), `is_active` = (`status` <> 'WITHDRAWN');
ALTER TABLE `users`
    DROP COLUMN `role`,
    DROP COLUMN `status`,
    DROP COLUMN `failed_login_count`,
    DROP COLUMN `locked_until`,
    DROP COLUMN `withdrawn_at`,
    CHANGE COLUMN `sex` `gender` VARCHAR(6) NOT NULL COMMENT 'MALE: MALE\nFEMALE: FEMALE',
    RENAME COLUMN `user_id` TO `id`,
    RENAME COLUMN `password` TO `hashed_password`,
    RENAME COLUMN `birth_date` TO `birthday`,
    RENAME COLUMN `last_login_at` TO `last_login`;"""


MODELS_STATE = (
    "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"
)
