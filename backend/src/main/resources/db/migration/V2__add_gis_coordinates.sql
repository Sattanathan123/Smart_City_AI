SET @complaints_latitude_sql = (
    SELECT IF(
        COUNT(*) = 0 AND (
            SELECT COUNT(*)
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'complaints'
        ) = 1,
        'ALTER TABLE complaints ADD COLUMN latitude FLOAT(53) NULL',
        'SELECT 1'
    )
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'complaints'
      AND COLUMN_NAME = 'latitude'
);
PREPARE complaints_latitude_stmt FROM @complaints_latitude_sql;
EXECUTE complaints_latitude_stmt;
DEALLOCATE PREPARE complaints_latitude_stmt;

SET @complaints_longitude_sql = (
    SELECT IF(
        COUNT(*) = 0 AND (
            SELECT COUNT(*)
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'complaints'
        ) = 1,
        'ALTER TABLE complaints ADD COLUMN longitude FLOAT(53) NULL',
        'SELECT 1'
    )
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'complaints'
      AND COLUMN_NAME = 'longitude'
);
PREPARE complaints_longitude_stmt FROM @complaints_longitude_sql;
EXECUTE complaints_longitude_stmt;
DEALLOCATE PREPARE complaints_longitude_stmt;

SET @projects_latitude_sql = (
    SELECT IF(
        COUNT(*) = 0 AND (
            SELECT COUNT(*)
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'projects'
        ) = 1,
        'ALTER TABLE projects ADD COLUMN latitude FLOAT(53) NULL',
        'SELECT 1'
    )
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'projects'
      AND COLUMN_NAME = 'latitude'
);
PREPARE projects_latitude_stmt FROM @projects_latitude_sql;
EXECUTE projects_latitude_stmt;
DEALLOCATE PREPARE projects_latitude_stmt;

SET @projects_longitude_sql = (
    SELECT IF(
        COUNT(*) = 0 AND (
            SELECT COUNT(*)
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'projects'
        ) = 1,
        'ALTER TABLE projects ADD COLUMN longitude FLOAT(53) NULL',
        'SELECT 1'
    )
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'projects'
      AND COLUMN_NAME = 'longitude'
);
PREPARE projects_longitude_stmt FROM @projects_longitude_sql;
EXECUTE projects_longitude_stmt;
DEALLOCATE PREPARE projects_longitude_stmt;
