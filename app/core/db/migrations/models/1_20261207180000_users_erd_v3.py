from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


# ERD v3.0 users·consents 정합. 기존 행을 보존하도록 컬럼은 이름만 바꾼다.
# 이름·전화번호는 수집하지 않으므로(SR-002) 삭제, is_admin → role, is_active → status.
# MySQL DDL은 자동 커밋되므로, 중복 이메일로 실패해도 테이블이 그대로 남도록 고유 인덱스를 먼저 건다.
async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `users` ADD UNIQUE INDEX `email` (`email`);
ALTER TABLE `users`
    RENAME COLUMN `id` TO `user_id`,
    RENAME COLUMN `hashed_password` TO `password`,
    RENAME COLUMN `birthday` TO `birth_date`,
    RENAME COLUMN `gender` TO `sex`;
ALTER TABLE `users`
    MODIFY COLUMN `sex` VARCHAR(6) NOT NULL COMMENT 'FEMALE: FEMALE\nMALE: MALE',
    ADD `role` VARCHAR(5) NOT NULL COMMENT 'USER: USER\nADMIN: ADMIN' DEFAULT 'USER',
    ADD `status` VARCHAR(10) NOT NULL COMMENT 'ACTIVE: ACTIVE\nRESTRICTED: RESTRICTED\nWITHDRAWN: WITHDRAWN' DEFAULT 'ACTIVE',
    ADD `failed_login_count` INT NOT NULL DEFAULT 0,
    ADD `locked_until` DATETIME(6),
    ADD `withdrawn_at` DATETIME(6);
UPDATE `users` SET `role` = IF(`is_admin`, 'ADMIN', 'USER'), `status` = IF(`is_active`, 'ACTIVE', 'WITHDRAWN');
ALTER TABLE `users`
    DROP COLUMN `name`,
    DROP COLUMN `phone_number`,
    DROP COLUMN `is_active`,
    DROP COLUMN `is_admin`,
    DROP COLUMN `last_login`;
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
    ADD `is_admin` BOOL NOT NULL DEFAULT 0,
    ADD `last_login` DATETIME(6);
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
    RENAME COLUMN `birth_date` TO `birthday`;"""


MODELS_STATE = (
    "eJztWltz2joQ/isentKZJGPMzWHmPBhwEp8GSA1pe1o6HmEr4ImRqS9NMp3896OVbXx3CU"
    "0TmOmLkVa7svbblVa75mdtZRvYck8l7Jj6stblftYIWmHayIwcczW0Xsd0IHhobjFWFPPM"
    "Xc9Bukept8hyMSUZ2NUdc+2ZNqFU4lsWEG2dMppkEZN8Yn73sebZC+wtsUMHvn6jZJMY+A"
    "G7UXd9p92a2DJSSzUNeDeja97jmtEU4p0zRnjbXNNty1+RmHn96C1tsuE2iQfUBSbYQR6G"
    "6T3Hh+XD6kI9I42ClcYswRITMga+Rb7lJdTdEgPdJoAfXY3LFFzAW06EerPTFBvtpkhZ2E"
    "o2lM5ToF6seyDIEBhNa09sHHko4GAwxrj9wI4LS8qB118ipxi9hEgGQrrwLIQRYFUYRoQY"
    "xNhxXgjFFXrQLEwWHji40GpVYPZRUvuXknpEud6BNjZ15sDHR+GQEIwBsDGQsDWeAWLIfp"
    "gA1nl+CwApVymAbCwNIH2jh4M9mAbx38l4VAxiQiQD5A2hCn41TN075izT9b7tJ6wVKILW"
    "sOiV6363kuAdDaXPWVz7V+MeQ8F2vYXDZmET9CjGcGTe3iU2PxDmSL+7R46h5UZswS7jzQ"
    "+thFWWgghaMKxAY9AvDCI3LjvQc8GF0StDi0853K0iS01WB9yPxinPMZlTbubrnU5z5s/P"
    "RPrk+XmHUkSeto12C+i6KEK7QZ9z4awJAkKddvQzo04HWi3W1nkYaDURzNfUjybqCc8L70"
    "5rGSO/xftfOGb2zEVp2ASltMOLnWeC0Gh0BL7RFlvNTqcl8psgmh+qiqY95QICamrr/TrC"
    "4hUyreeEho3AywSHP45yKjQ0t4kMzfLA0MzFhSVyl9jQ1sh1722nwGXLkUzKHGikFcRtIq"
    "0glkdaGEsjOjcdb6lRh8V5MAeUWgxmWioDJ5A9c4VPo/H9A7YCx4E0lTMYufih2NNk4q8Y"
    "QAqdHREd54AKRd/Y4Wrn8lC6krtc8DsjQQ+e2bC1jSO2t3DDdqkTtrMu6NhWgfNth28k+3"
    "oA124mslrLQwzkLgfPGZEGQ2XU5djPLgBvk5KUJyS5dIRi5/nuzi68kX5FkKX+VPkoF8Ac"
    "DFBs2e+MqPJkqir9qTzocnF7Rj4p08uBKn2iZtg0dzFFfbvspiK5yVrjlkZ0GsMse2ESCr"
    "NflOaUXruKhX99A3spw/C/fQP7zepFjKNl63cUCgpB0ZVqEAahYhizslURDBpbwBnepPYj"
    "iE2VId0L0vA6lTVCaIMRgVEfM9Tckb2ZhO0gDrrcl/FIziaXG77plxqsCfmerRH7XkNGUu"
    "2IHJHSCb+DAVoNFWyGalOmJV/AkG9xz6M6GGNiPYZ+dCCWDV2+0rD+2tjRsGnJv4Z9U8OG"
    "i4/tem96S8NB92QHy2Zl/56+b3D6PqMUmKrLuhgAyFm8F0qev1exhbzibwJhma8fzLKfW/"
    "Yp8taIGnn/nyyIRogU1EQTYJWXRZN2eUZlNBKD4uS80cZQWJw36bN5y2dqjUjHfFzCFIUW"
    "tBs6tFs6DDTqjaAiSTsCX4fypdGG6qbeQYyB16GKyRs69w90RbEFtVAoas51nVU7jZYONU"
    "/2IqMlnnFHqvzhRLqZXp7wfOOYg1Jno11Vaj1ghX5du/2aLLqGmgZbC6xOz4MgWH57sRrv"
    "3/Lu8fPKu1mj7JJuZ+d469LRtap8lPr/aRfySFalqy6XIczIpSxdTS81GsmkLpfozIgylC"
    "5k7Vod9+XJRBlddLksZUaubyaX2mg8Vc6VvjRVxjRhz5FmRP48ldWRdKVJSpdLdHZK6asM"
    "v0npO+UpfSeb0tMV+Csw2g5f0ItkD7M+LWxTKhHKSyVCrlQSHGoFh5ZtWxiRkq/pG6EMjH"
    "MqtZ84Vh1E4/FV6hrZUzLH0uhm2JOpwzJcKZPppU6rLJo73NdTgoeZiB36bT2VUse3gD/0"
    "vXY/bPZ6MT2XC6XBziN9bjvYXJD3+DEXzItTnuifDfuHclm+Q8k0Rd/cIpMORNWjSuHgnO"
    "lLk740kGtPr/lXkqf/AWBA6Nk="
)
