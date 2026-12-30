from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


# ERD v3.0 MVP 핵심 테이블 24개 생성 (aerich migrate 생성 DDL + ENGINE 명시 + 초기 데이터).
# ERD 복합 PK(notification_settings, determination_reasons, challenge_log_items, weekly_challenge_results,
# weekly_summaries)와 user_streaks(PK user_id)는 Tortoise가 복합 PK를 지원하지 않아 대리 키 id + 고유 제약으로 만든다.
# message_templates는 MVP 범위 밖이라 notifications.template_code에는 FK를 걸지 않는다.
# 초기 데이터: 챌린지 설계서 v0.3 5장 MVP 챌린지 5개(challenge_id는 API 명세서 v0.2 예시 110·211·212·213·310),
# 5.2.1 운동 종목 초안 18개(집 운동 3종 id 11·12·13 — API 35 예시), 통합 모델 버전 unified-pct-v0.2-candidate(DR-030, #122).
async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `notifications` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `ntf_type` VARCHAR(18) NOT NULL COMMENT 'CHALLENGE_REMINDER: CHALLENGE_REMINDER\nHEALTH_RECORD: HEALTH_RECORD\nWEEKLY_SUMMARY: WEEKLY_SUMMARY\nCHECKUP: CHECKUP\nACHIEVEMENT: ACHIEVEMENT\nSERVICE_NOTICE: SERVICE_NOTICE',
    `template_code` VARCHAR(20) NOT NULL,
    `link_target` VARCHAR(255),
    `is_read` BOOL NOT NULL DEFAULT 0,
    `resolved_at` DATETIME(6),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `expires_at` DATETIME(6) NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_notifica_users_e6f60ccf` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_notificatio_user_id_3674cf` (`user_id`, `is_read`, `created_at`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 notifications — 웹 내부 알림함 (REQ-NOTI-001·006·007).';
        CREATE TABLE IF NOT EXISTS `notification_settings` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `ntf_type` VARCHAR(18) NOT NULL COMMENT 'CHALLENGE_REMINDER: CHALLENGE_REMINDER\nHEALTH_RECORD: HEALTH_RECORD\nWEEKLY_SUMMARY: WEEKLY_SUMMARY\nCHECKUP: CHECKUP\nACHIEVEMENT: ACHIEVEMENT\nSERVICE_NOTICE: SERVICE_NOTICE',
    `ntf_enabled` BOOL NOT NULL DEFAULT 1,
    `ntf_time` TIME(6),
    `ntf_flg_mon` BOOL NOT NULL DEFAULT 1,
    `ntf_flg_tue` BOOL NOT NULL DEFAULT 1,
    `ntf_flg_wed` BOOL NOT NULL DEFAULT 1,
    `ntf_flg_thu` BOOL NOT NULL DEFAULT 1,
    `ntf_flg_fri` BOOL NOT NULL DEFAULT 1,
    `ntf_flg_sat` BOOL NOT NULL DEFAULT 1,
    `ntf_flg_sun` BOOL NOT NULL DEFAULT 1,
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_notificatio_user_id_ec479c` (`user_id`, `ntf_type`),
    CONSTRAINT `fk_notifica_users_29e1f364` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 notification_settings — 알림 종류별 켜기·끄기·요일·시각 (REQ-NOTI-001·006).';
        CREATE TABLE IF NOT EXISTS `checkup_records` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `checkup_date` DATE NOT NULL,
    `ldl_cholesterol` INT,
    `tg_status` VARCHAR(9) NOT NULL COMMENT 'UNDER_400: UNDER_400\nOVER_400: OVER_400\nUNKNOWN: UNKNOWN' DEFAULT 'UNKNOWN',
    `waist_size` DECIMAL(4,1),
    `pressure_systolic` INT,
    `input_source` VARCHAR(13) NOT NULL COMMENT 'DIRECT: DIRECT\nOCR_CONFIRMED: OCR_CONFIRMED',
    `confirmed_at` DATETIME(6) NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_checkup__users_8988e799` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_checkup_rec_user_id_c2165f` (`user_id`, `checkup_date`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 checkup_records — 검사 결과 (REQ-ASMT-004·008·009, IN-012·017·018·031~034, DR-021).';
        CREATE TABLE IF NOT EXISTS `questionnaires` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `menopause_status` VARCHAR(12) COMMENT 'PRE: PRE\nEARLY_PERI: EARLY_PERI\nLATE_PERI: LATE_PERI\nPOST: POST\nUNDETERMINED: UNDETERMINED',
    `menstrual_confounder` VARCHAR(7) COMMENT 'YES: YES\nNO: NO\nUNKNOWN: UNKNOWN',
    `high_ldl_diagnosed` VARCHAR(7) COMMENT 'YES: YES\nNO: NO\nUNKNOWN: UNKNOWN',
    `lipid_lowering_med` VARCHAR(7) COMMENT 'YES: YES\nNO: NO\nUNKNOWN: UNKNOWN',
    `smoking_status` VARCHAR(7) COMMENT 'NEVER: NEVER\nFORMER: FORMER\nCURRENT: CURRENT',
    `height` DECIMAL(4,1),
    `weight` DECIMAL(4,1),
    `exercise_days_per_week` INT,
    `exercise_minutes` INT,
    `exercise_intensity` VARCHAR(8) COMMENT 'LIGHT: LIGHT\nMODERATE: MODERATE\nVIGOROUS: VIGOROUS',
    `exercise_restriction` VARCHAR(13) COMMENT 'NONE: NONE\nLIGHT_WALK_OK: LIGHT_WALK_OK\nSEATED_ONLY: SEATED_ONLY\nPROHIBITED: PROHIBITED\nUNKNOWN: UNKNOWN',
    `diet_restriction` VARCHAR(7) COMMENT 'YES: YES\nNO: NO\nUNKNOWN: UNKNOWN',
    `is_completed` BOOL NOT NULL DEFAULT 0,
    `completed_at` DATETIME(6),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_question_users_6e78cc02` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_questionnai_user_id_9d296a` (`user_id`, `created_at`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 questionnaires — 초기 건강 평가·재평가 (REQ-ASMT-001·005·007, IN-016·021~049).';
        CREATE TABLE IF NOT EXISTS `record_change_logs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `record_table` VARCHAR(50) NOT NULL,
    `record_id` BIGINT NOT NULL,
    `change_type` VARCHAR(6) NOT NULL COMMENT 'UPDATE: UPDATE\nDELETE: DELETE',
    `changed_fields` VARCHAR(255),
    `changed_at` DATETIME(6) NOT NULL,
    `expires_at` DATETIME(6) NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_record_c_users_a0b5636f` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_record_chan_user_id_0092cd` (`user_id`, `changed_at`),
    KEY `idx_record_chan_expires_9acadb` (`expires_at`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 record_change_logs — 건강기록 수정·삭제 메타데이터 (REQ-LOG-005, TBD-018).';
        CREATE TABLE IF NOT EXISTS `blood_pressure_logs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `measured_at` DATETIME(6) NOT NULL,
    `pressure_systolic` INT NOT NULL,
    `pressure_diastolic` INT NOT NULL,
    `measure_timing` VARCHAR(19) NOT NULL COMMENT 'JUST_NOW: JUST_NOW\nTODAY: TODAY\nONE_TWO_DAYS_AGO: ONE_TWO_DAYS_AGO\nTHREE_PLUS_DAYS_AGO: THREE_PLUS_DAYS_AGO',
    `is_remeasure` BOOL NOT NULL DEFAULT 0,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_blood_pr_users_c02b8219` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_blood_press_user_id_c48b90` (`user_id`, `measured_at`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 blood_pressure_logs — 가정혈압 (REQ-LOG-003, IN-064, SR-035, NFR-103, DR-014).';
        CREATE TABLE IF NOT EXISTS `health_logs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `log_date` DATE NOT NULL,
    `weight` DECIMAL(4,1),
    `waist_size` DECIMAL(4,1),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_health_l_users_531853c1` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_health_logs_user_id_6df516` (`user_id`, `log_date`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 health_logs — 체중·허리둘레 기록 (REQ-LOG-002, IN-063, DR-023).';
        CREATE TABLE IF NOT EXISTS `safety_alerts` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `alert_type` VARCHAR(17) NOT NULL COMMENT 'EMERGENCY_119: EMERGENCY_119\nREMEASURE: REMEASURE\nCONTACT_CLINICIAN: CONTACT_CLINICIAN\nCLINIC_VISIT: CLINIC_VISIT\nCONSULT: CONSULT',
    `reason_code` VARCHAR(50) NOT NULL,
    `source` VARCHAR(13) NOT NULL COMMENT 'BP_LOG: BP_LOG\nCHECKUP: CHECKUP\nEXERCISE_LOG: EXERCISE_LOG\nQUESTIONNAIRE: QUESTIONNAIRE\nMRS_LOG: MRS_LOG\nCHALLENGE_LOG: CHALLENGE_LOG\nCOACH: COACH',
    `restricts_challenge` BOOL NOT NULL DEFAULT 0,
    `cleared_at` DATETIME(6),
    `cleared_reason` VARCHAR(19) COMMENT 'REMEASURE_NORMAL: REMEASURE_NORMAL\nCLINICIAN_CONFIRMED: CLINICIAN_CONFIRMED',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_safety_a_users_c8d14998` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_safety_aler_user_id_184f70` (`user_id`, `created_at`),
    KEY `idx_safety_aler_user_id_23d619` (`user_id`, `cleared_at`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 safety_alerts — 입력 화면에서 바로 보여준 안전 안내 이력 (SR-014·033·035, REQ-NOTI-002).';
        CREATE TABLE IF NOT EXISTS `model_versions` (
    `model_version` VARCHAR(50) NOT NULL PRIMARY KEY,
    `model_name` VARCHAR(7) NOT NULL COMMENT 'MODEL_1: MODEL_1\nMODEL_2: MODEL_2\nUNIFIED: UNIFIED',
    `description` VARCHAR(500),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 model_versions — 모델 버전 관리 (DR-013, DR-030).';
        CREATE TABLE IF NOT EXISTS `model_determinations` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `trigger_type` VARCHAR(14) NOT NULL COMMENT 'INITIAL: INITIAL\nCHECKUP_UPDATE: CHECKUP_UPDATE\nPROFILE_UPDATE: PROFILE_UPDATE\nLDL_EXPIRED: LDL_EXPIRED\nAGE_BOUNDARY: AGE_BOUNDARY\nUSER_REQUEST: USER_REQUEST',
    `status` VARCHAR(11) NOT NULL COMMENT 'DONE: DONE\nINPUT_ERROR: INPUT_ERROR\nFAILED: FAILED',
    `branch` VARCHAR(1) COMMENT 'A: A\nB: B\nC: C',
    `applied_model` VARCHAR(7) COMMENT 'MODEL_1: MODEL_1\nMODEL_2: MODEL_2\nUNIFIED: UNIFIED',
    `care_track` VARCHAR(13) COMMENT 'PREVENTION: PREVENTION\nMANAGEMENT: MANAGEMENT\nPENDING_VISIT: PENDING_VISIT',
    `provision_status` VARCHAR(20) NOT NULL COMMENT 'NOT_APPROVED: NOT_APPROVED\nLEGAL_REVIEW_PENDING: LEGAL_REVIEW_PENDING\nAPPROVED: APPROVED' DEFAULT 'NOT_APPROVED',
    `policy_version` VARCHAR(20) NOT NULL,
    `determined_at` DATETIME(6) NOT NULL,
    `checkup_record_id` BIGINT,
    `model_version` VARCHAR(50),
    `questionnaire_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_model_de_checkup__000ff7b5` FOREIGN KEY (`checkup_record_id`) REFERENCES `checkup_records` (`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_model_de_model_ve_04f35e82` FOREIGN KEY (`model_version`) REFERENCES `model_versions` (`model_version`) ON DELETE RESTRICT,
    CONSTRAINT `fk_model_de_question_b6470fd1` FOREIGN KEY (`questionnaire_id`) REFERENCES `questionnaires` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_model_de_users_0e15b5d7` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_model_deter_user_id_0bb61a` (`user_id`, `determined_at`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 model_determinations — 모델 적용 판정 이력 (REQ-PRED-001~002·005·011·012, NFR-107).';
        CREATE TABLE IF NOT EXISTS `determination_reasons` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `reason_code` VARCHAR(22) NOT NULL COMMENT 'MALE: MALE\nOUT_OF_AGE_RANGE: OUT_OF_AGE_RANGE\nMENOPAUSE_UNKNOWN: MENOPAUSE_UNKNOWN\nMENSTRUAL_CONFOUNDER: MENSTRUAL_CONFOUNDER\nEXISTING_HIGH_LDL: EXISTING_HIGH_LDL\nLDL_OVER_160: LDL_OVER_160\nLDL_OVER_190: LDL_OVER_190\nLDL_TG_OVER_400: LDL_TG_OVER_400\nTG_UNKNOWN: TG_UNKNOWN\nINPUT_OUT_OF_RANGE: INPUT_OUT_OF_RANGE\nREQUIRED_INPUT_MISSING: REQUIRED_INPUT_MISSING\nLDL_MISSING: LDL_MISSING\nLDL_EXPIRED: LDL_EXPIRED',
    `determination_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_determinati_determi_feda2e` (`determination_id`, `reason_code`),
    CONSTRAINT `fk_determin_model_de_12906596` FOREIGN KEY (`determination_id`) REFERENCES `model_determinations` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 determination_reasons — 판정 사유 코드, 한 판정에 여러 개 (REQ-PRED-004, TBD-023).';
        CREATE TABLE IF NOT EXISTS `risk_predictions` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `probability` DECIMAL(5,4),
    `input_snapshot` JSON NOT NULL,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `model_version` VARCHAR(50) NOT NULL,
    `determination_id` BIGINT NOT NULL UNIQUE,
    CONSTRAINT `fk_risk_pre_model_ve_5fdfb742` FOREIGN KEY (`model_version`) REFERENCES `model_versions` (`model_version`) ON DELETE RESTRICT,
    CONSTRAINT `fk_risk_pre_model_de_a9421235` FOREIGN KEY (`determination_id`) REFERENCES `model_determinations` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 risk_predictions — B 분기 예측 이력 (REQ-PRED-006·009·011·013, REQ-DASH-003·004, SR-012·040).';
        CREATE TABLE IF NOT EXISTS `challenges` (
    `challenge_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `code` VARCHAR(10) NOT NULL UNIQUE,
    `category` VARCHAR(8) NOT NULL COMMENT 'DIET: DIET\nACTIVITY: ACTIVITY\nWAIST: WAIST\nSMOKING: SMOKING\nALCOHOL: ALCOHOL\nOUTDOOR: OUTDOOR\nREST: REST',
    `title` VARCHAR(20) NOT NULL,
    `description` VARCHAR(255) NOT NULL,
    `challenge_cycle` VARCHAR(6) NOT NULL COMMENT 'DAILY: DAILY\nWEEKLY: WEEKLY' DEFAULT 'WEEKLY',
    `goal_type` VARCHAR(15) NOT NULL COMMENT 'WEEKLY_DAYS: WEEKLY_DAYS\nWEEKLY_COUNT: WEEKLY_COUNT\nWEEKLY_TOTAL: WEEKLY_TOTAL\nONCE: ONCE\nEVENT_RATIO: EVENT_RATIO\nTOOL: TOOL\nDAILY_CHECKLIST: DAILY_CHECKLIST\nSTREAK: STREAK',
    `level_targets` JSON,
    `intensity` VARCHAR(8) COMMENT 'LIGHT: LIGHT\nMODERATE: MODERATE\nVIGOROUS: VIGOROUS',
    `is_core` BOOL NOT NULL DEFAULT 1,
    `is_high_volume` BOOL NOT NULL DEFAULT 0,
    `recommend_rule` VARCHAR(20),
    `safety_exclusion_rules` JSON,
    `clinical_guideline_ref` VARCHAR(50),
    `source_label` VARCHAR(255),
    `verify_method` VARCHAR(50),
    `is_physical` BOOL NOT NULL DEFAULT 0,
    `is_active` BOOL NOT NULL DEFAULT 1,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `updated_by` BIGINT,
    CONSTRAINT `fk_challeng_users_9a8a981d` FOREIGN KEY (`updated_by`) REFERENCES `users` (`user_id`) ON DELETE SET NULL
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 challenges — 챌린지 마스터 (챌린지 설계서 v0.3 3·5장, REQ-CHAL-002·010, REQ-ADMIN-007).';
        CREATE TABLE IF NOT EXISTS `exercise_types` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `name` VARCHAR(50) NOT NULL UNIQUE,
    `exercise_class` VARCHAR(11) NOT NULL COMMENT 'AEROBIC: AEROBIC\nSTRENGTH: STRENGTH\nFLEXIBILITY: FLEXIBILITY',
    `default_intensity` VARCHAR(8) NOT NULL COMMENT 'LIGHT: LIGHT\nMODERATE: MODERATE\nVIGOROUS: VIGOROUS',
    `is_seated` BOOL NOT NULL DEFAULT 0,
    `sort_order` INT,
    `is_active` BOOL NOT NULL DEFAULT 1
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 exercise_types — 운동 종목 (챌린지 설계서 v0.3 5.2·5.2.1, REQ-LOG-001).';
        CREATE TABLE IF NOT EXISTS `exercise_logs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `log_date` DATE NOT NULL,
    `custom_name` VARCHAR(30),
    `minutes` INT NOT NULL,
    `intensity` VARCHAR(8) NOT NULL COMMENT 'LIGHT: LIGHT\nMODERATE: MODERATE\nVIGOROUS: VIGOROUS',
    `source` VARCHAR(6) NOT NULL COMMENT 'TIMER: TIMER\nMANUAL: MANUAL' DEFAULT 'MANUAL',
    `rounds` INT,
    `sets` INT,
    `reps` INT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `exercise_type_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_exercise_exercise_c6b47817` FOREIGN KEY (`exercise_type_id`) REFERENCES `exercise_types` (`id`) ON DELETE RESTRICT,
    CONSTRAINT `fk_exercise_users_34e1426d` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_exercise_lo_user_id_93300a` (`user_id`, `log_date`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 exercise_logs — 운동 기록 (IN-062, REQ-LOG-001, REQ-CHAL-005, 챌린지 설계서 v0.3 5.2.1·6.6).';
        CREATE TABLE IF NOT EXISTS `user_challenges` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `current_level` INT NOT NULL DEFAULT 1,
    `status` VARCHAR(11) NOT NULL COMMENT 'ACTIVE: ACTIVE\nMAINTENANCE: MAINTENANCE\nPAUSED: PAUSED\nSAFETY_HOLD: SAFETY_HOLD\nENDED: ENDED' DEFAULT 'ACTIVE',
    `started_on` DATE NOT NULL,
    `ended_on` DATE,
    `end_reason` VARCHAR(17) COMMENT 'USER_STOPPED: USER_STOPPED\nADMIN_DEACTIVATED: ADMIN_DEACTIVATED\nSAFETY_EXCLUDED: SAFETY_EXCLUDED\nCOMPLETED: COMPLETED',
    `quit_intention` VARCHAR(7) COMMENT 'YES: YES\nNO: NO\nUNKNOWN: UNKNOWN',
    `streak_days` INT,
    `total_days` INT,
    `best_streak_days` INT,
    `streak_confirmed_until` DATE,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `challenge_id` BIGINT NOT NULL,
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_user_cha_challeng_fdd26b7d` FOREIGN KEY (`challenge_id`) REFERENCES `challenges` (`challenge_id`) ON DELETE RESTRICT,
    CONSTRAINT `fk_user_cha_users_6d16968a` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_user_challe_user_id_1d8bec` (`user_id`, `status`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 user_challenges — 사용자가 수락한 챌린지 (REQ-CHAL-002·006·008, IN-050·094).';
        CREATE TABLE IF NOT EXISTS `challenge_logs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `log_date` DATE NOT NULL,
    `is_done` BOOL,
    `event_result` VARCHAR(8) COMMENT 'NO_EVENT: NO_EVENT\nKEPT: KEPT\nNOT_KEPT: NOT_KEPT',
    `checklist_closed_at` DATETIME(6),
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `exercise_log_id` BIGINT,
    `user_challenge_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_challenge_l_user_ch_739c98` (`user_challenge_id`, `log_date`),
    CONSTRAINT `fk_challeng_exercise_e836c437` FOREIGN KEY (`exercise_log_id`) REFERENCES `exercise_logs` (`id`) ON DELETE SET NULL,
    CONSTRAINT `fk_challeng_user_cha_2a54cbeb` FOREIGN KEY (`user_challenge_id`) REFERENCES `user_challenges` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 challenge_logs — 챌린지 일별 기록 (REQ-CHAL-004·006, 챌린지 설계서 v0.3 5.1·6장).';
        CREATE TABLE IF NOT EXISTS `challenge_log_items` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `item_code` VARCHAR(6) NOT NULL,
    `result` VARCHAR(8) NOT NULL COMMENT 'KEPT: KEPT\nNOT_KEPT: NOT_KEPT',
    `was_suggested` BOOL NOT NULL DEFAULT 0,
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `challenge_log_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_challenge_l_challen_74ad96` (`challenge_log_id`, `item_code`),
    CONSTRAINT `fk_challeng_challeng_b6a88042` FOREIGN KEY (`challenge_log_id`) REFERENCES `challenge_logs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 challenge_log_items — DIT-10 확인 항목 결과 (REQ-FOOD-003, 챌린지 설계서 v0.3 5.1·9장).';
        CREATE TABLE IF NOT EXISTS `meal_logs` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `eaten_at` DATETIME(6) NOT NULL,
    `meal_date` DATE NOT NULL,
    `meal_type` VARCHAR(9) NOT NULL COMMENT 'BREAKFAST: BREAKFAST\nLUNCH: LUNCH\nDINNER: DINNER\nSNACK: SNACK',
    `input_source` VARCHAR(15) NOT NULL COMMENT 'DIRECT: DIRECT\nPHOTO_CONFIRMED: PHOTO_CONFIRMED',
    `feedback_content` LONGTEXT,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_meal_log_users_93d9ca22` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_meal_logs_user_id_156505` (`user_id`, `meal_date`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 meal_logs — 식단 기록 (P1, REQ-FOOD-001~003, IN-081·084·085, SR-018·039).';
        CREATE TABLE IF NOT EXISTS `meal_items` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `food_name` VARCHAR(100) NOT NULL,
    `meal_log_id` BIGINT NOT NULL,
    CONSTRAINT `fk_meal_ite_meal_log_2efe3de1` FOREIGN KEY (`meal_log_id`) REFERENCES `meal_logs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 meal_items — 식단 음식명 (IN-082). 칼로리·영양성분·섭취량 없음 (IN-083 폐기).';
        CREATE TABLE IF NOT EXISTS `user_streaks` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `current_weeks` INT NOT NULL DEFAULT 0,
    `best_weeks` INT NOT NULL DEFAULT 0,
    `current_days` INT NOT NULL DEFAULT 0,
    `best_days` INT NOT NULL DEFAULT 0,
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL UNIQUE,
    CONSTRAINT `fk_user_str_users_318c0268` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 user_streaks — 서비스 전체 연속 기록 (REQ-GAME-001). TOOL 챌린지 제외.';
        CREATE TABLE IF NOT EXISTS `weekly_challenge_results` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `week_start` DATE NOT NULL,
    `level` INT NOT NULL,
    `target_value` DECIMAL(6,1) NOT NULL,
    `actual_value` DECIMAL(6,1),
    `achievement_rate` INT,
    `result` VARCHAR(9) NOT NULL COMMENT 'ACHIEVED: ACHIEVED\nALMOST: ALMOST\nSTARTED: STARTED\nRESTED: RESTED\nNO_RECORD: NO_RECORD',
    `computed_at` DATETIME(6) NOT NULL,
    `user_challenge_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_weekly_chal_user_ch_c25503` (`user_challenge_id`, `week_start`),
    CONSTRAINT `fk_weekly_c_user_cha_f50c9373` FOREIGN KEY (`user_challenge_id`) REFERENCES `user_challenges` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 weekly_challenge_results — 챌린지별 주간 결과 (REQ-CHAL-004, REQ-DASH-005).';
        CREATE TABLE IF NOT EXISTS `weekly_summaries` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `week_start` DATE NOT NULL,
    `overall_rate` INT,
    `result` VARCHAR(9) NOT NULL COMMENT 'ACHIEVED: ACHIEVED\nALMOST: ALMOST\nSTARTED: STARTED\nRESTED: RESTED\nNO_RECORD: NO_RECORD',
    `recorded_days` INT NOT NULL DEFAULT 0,
    `streak_weeks` INT NOT NULL DEFAULT 0,
    `computed_at` DATETIME(6) NOT NULL,
    `user_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_weekly_summ_user_id_32635b` (`user_id`, `week_start`),
    CONSTRAINT `fk_weekly_s_users_d22c40ab` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 weekly_summaries — 주간 요약 (REQ-NOTI-004, REQ-DASH-002).';
        CREATE TABLE IF NOT EXISTS `health_reports` (
    `id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `period_start` DATE NOT NULL,
    `period_end` DATE NOT NULL,
    `include_sections` JSON,
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `user_id` BIGINT NOT NULL,
    CONSTRAINT `fk_health_r_users_b7605719` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
    KEY `idx_health_repo_user_id_0b445d` (`user_id`, `created_at`)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COMMENT='ERD v3.0 health_reports — 의료진 상담용 리포트 요청 조건 (P1, REQ-RPT-001~003, API 48~51).';
        INSERT INTO `model_versions` (`model_version`, `model_name`, `description`) VALUES
    ('unified-pct-v0.2-candidate', 'UNIFIED', '통합 모델 — 계수는 v0.1과 같고 통합 국건영 LDL-C 백분위 표 v0.2 적용(측정 방법 미수집, DR-030, AI #122). 교육 프로젝트 B 분기 예측·SHAP 전용, 실제 출시 시 제외(SR-040)');
        INSERT INTO `challenges` (`challenge_id`, `code`, `category`, `title`, `description`, `challenge_cycle`, `goal_type`, `level_targets`, `intensity`, `is_core`, `is_high_volume`, `recommend_rule`, `safety_exclusion_rules`, `clinical_guideline_ref`, `source_label`, `verify_method`, `is_physical`, `is_active`) VALUES
    (110, 'DIT-10', 'DIET', '식단 사진 기록', '가정통신문과 일일 식사 확인 표로 식습관 실천 항목을 확인해 보세요.', 'WEEKLY', 'DAILY_CHECKLIST', '{"level_1": 3, "level_2": 5, "level_3": 7, "unit": "일"}', NULL, 1, 0, 'R-DIET', '[]', 'G1,G2', '출처: 한국지질·동맥경화학회 「이상지질혈증 진료지침」 제5판(2022)', 'PHOTO,BUTTON', 0, 1),
    (211, 'ACT-11', 'ACTIVITY', '제자리 걷기', '1분 한 판을 원하는 만큼 이어 하며 앉아 있는 시간을 줄여 보세요.', 'WEEKLY', 'WEEKLY_TOTAL', '{"level_1": 60, "level_2": 100, "level_3": 150, "unit": "분"}', 'LIGHT', 1, 0, 'R-ACT', '["PROHIBITED", "SEATED_ONLY", "UNKNOWN"]', 'G7,G1,G5,G6', '출처: 보건복지부·한국건강증진개발원 「한국인을 위한 신체활동 지침서」(2023)', 'CAMERA,TIMER,BUTTON', 1, 1),
    (212, 'ACT-12', 'ACTIVITY', '스쿼트', '1분 동안 자기 속도로 가볍게 앉았다 일어나요. 의자 등받이를 잡아도 돼요.', 'WEEKLY', 'WEEKLY_DAYS', '{"level_1": 1, "level_2": 2, "level_3": 3, "unit": "일"}', 'MODERATE', 1, 0, 'R-ACT', '["LIGHT_WALK_OK", "SEATED_ONLY", "PROHIBITED", "UNKNOWN"]', 'G5,G6,G1,R12', '출처: 보건복지부·한국건강증진개발원 「한국인을 위한 신체활동 지침서」(2023)', 'CAMERA,TIMER,BUTTON', 1, 1),
    (213, 'ACT-13', 'ACTIVITY', '앉아서 팔 들기', '의자에 앉아 1분 동안 팔을 들었다 내려요. 운동 범위가 제한된 분도 할 수 있어요.', 'WEEKLY', 'WEEKLY_DAYS', '{"level_1": 3, "level_2": 5, "level_3": 5, "unit": "일"}', 'LIGHT', 1, 0, 'R-ACT', '["PROHIBITED", "UNKNOWN"]', 'G6', '출처: 보건복지부·한국건강증진개발원 「한국인을 위한 신체활동 지침서」(2023)', 'CAMERA,TIMER,BUTTON', 1, 1),
    (310, 'SMK-10', 'SMOKING', '금연 연속 일수', '하루 한 번 「피우지 않았어요 / 피웠어요」를 눌러 출석부에 남겨요.', 'DAILY', 'STREAK', NULL, NULL, 1, 0, 'R-SMOKE', '[]', 'G1', '출처: 한국지질·동맥경화학회 「이상지질혈증 진료지침」 제5판(2022)', 'BUTTON', 0, 1);
        INSERT INTO `exercise_types` (`id`, `name`, `exercise_class`, `default_intensity`, `is_seated`, `sort_order`, `is_active`) VALUES
    (11, '제자리 걷기', 'AEROBIC', 'LIGHT', 0, 1, 1),
    (12, '스쿼트', 'STRENGTH', 'MODERATE', 0, 2, 1),
    (2, '걷기', 'AEROBIC', 'LIGHT', 0, 3, 1),
    (1, '빠르게 걷기', 'AEROBIC', 'MODERATE', 0, 4, 1),
    (3, '등산', 'AEROBIC', 'MODERATE', 0, 5, 1),
    (4, '러닝·조깅', 'AEROBIC', 'VIGOROUS', 0, 6, 1),
    (5, '자전거', 'AEROBIC', 'MODERATE', 0, 7, 1),
    (6, '수영·아쿠아로빅', 'AEROBIC', 'MODERATE', 0, 8, 1),
    (7, '댄스·에어로빅·줌바', 'AEROBIC', 'MODERATE', 0, 9, 1),
    (8, '배드민턴·탁구·테니스', 'AEROBIC', 'MODERATE', 0, 10, 1),
    (9, '골프', 'AEROBIC', 'MODERATE', 0, 11, 1),
    (14, '헬스 – 근력 (기구·덤벨)', 'STRENGTH', 'MODERATE', 0, 12, 1),
    (15, '맨몸 근력 (스쿼트·벽 밀기 등)', 'STRENGTH', 'MODERATE', 0, 13, 1),
    (16, '필라테스', 'STRENGTH', 'MODERATE', 0, 14, 1),
    (10, '헬스 – 유산소 (러닝머신·사이클)', 'AEROBIC', 'MODERATE', 0, 15, 1),
    (17, '요가', 'STRENGTH', 'LIGHT', 0, 16, 1),
    (18, '스트레칭·체조', 'FLEXIBILITY', 'LIGHT', 0, 17, 1),
    (13, '앉아서 하는 운동', 'STRENGTH', 'LIGHT', 1, 18, 1);"""


# FK를 참조하는 테이블부터 지운다 (초기 데이터는 테이블과 함께 지워짐).
async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `health_reports`;
        DROP TABLE IF EXISTS `weekly_summaries`;
        DROP TABLE IF EXISTS `weekly_challenge_results`;
        DROP TABLE IF EXISTS `user_streaks`;
        DROP TABLE IF EXISTS `meal_items`;
        DROP TABLE IF EXISTS `meal_logs`;
        DROP TABLE IF EXISTS `challenge_log_items`;
        DROP TABLE IF EXISTS `challenge_logs`;
        DROP TABLE IF EXISTS `user_challenges`;
        DROP TABLE IF EXISTS `exercise_logs`;
        DROP TABLE IF EXISTS `exercise_types`;
        DROP TABLE IF EXISTS `challenges`;
        DROP TABLE IF EXISTS `risk_predictions`;
        DROP TABLE IF EXISTS `determination_reasons`;
        DROP TABLE IF EXISTS `model_determinations`;
        DROP TABLE IF EXISTS `model_versions`;
        DROP TABLE IF EXISTS `safety_alerts`;
        DROP TABLE IF EXISTS `health_logs`;
        DROP TABLE IF EXISTS `blood_pressure_logs`;
        DROP TABLE IF EXISTS `record_change_logs`;
        DROP TABLE IF EXISTS `questionnaires`;
        DROP TABLE IF EXISTS `checkup_records`;
        DROP TABLE IF EXISTS `notification_settings`;
        DROP TABLE IF EXISTS `notifications`;"""


MODELS_STATE = (
    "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"
)
