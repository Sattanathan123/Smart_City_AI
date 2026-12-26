package com.smartcity;

import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MigrationReliabilityTest {

    @Test
    void initialAndGisMigrationsArePresentAndNonDestructive() throws Exception {
        Path initial = Path.of("src/main/resources/db/migration/V1__initial_schema.sql");
        Path gis = Path.of("src/main/resources/db/migration/V2__add_gis_coordinates.sql");
        Path chat = Path.of("src/main/resources/db/migration/V3__add_chat_messages.sql");
        Path properties = Path.of("src/main/resources/application.properties");

        String initialSql = Files.readString(initial, StandardCharsets.UTF_8);
        String gisSql = Files.readString(gis, StandardCharsets.UTF_8);
        String chatSql = Files.readString(chat, StandardCharsets.UTF_8);
        String applicationProperties = Files.readString(properties, StandardCharsets.UTF_8);

        assertTrue(initialSql.contains("CREATE TABLE IF NOT EXISTS users"));
        assertTrue(initialSql.contains("CREATE TABLE IF NOT EXISTS projects"));
        assertTrue(initialSql.contains("CREATE TABLE IF NOT EXISTS complaints"));
        assertTrue(initialSql.contains("latitude FLOAT(53)"));
        assertTrue(initialSql.contains("longitude FLOAT(53)"));
        assertTrue(initialSql.contains("role VARCHAR(255)"));
        assertTrue(initialSql.contains("is_read BIT(1) NOT NULL DEFAULT 0"));

        assertTrue(gisSql.contains("ADD COLUMN latitude"));
        assertTrue(gisSql.contains("ADD COLUMN longitude"));
        assertFalse(gisSql.toUpperCase().contains("DROP TABLE"));
        assertFalse(gisSql.toUpperCase().contains("TRUNCATE"));
        assertFalse(gisSql.toUpperCase().contains("DELETE FROM"));

        assertTrue(chatSql.contains("CREATE TABLE IF NOT EXISTS chat_messages"));
        assertTrue(chatSql.contains("user_id BIGINT NOT NULL"));
        assertTrue(chatSql.contains("ai_powered BIT(1) NOT NULL DEFAULT 0"));
        assertFalse(chatSql.toUpperCase().contains("DROP TABLE"));
        assertFalse(chatSql.toUpperCase().contains("TRUNCATE"));
        assertFalse(chatSql.toUpperCase().contains("DELETE FROM"));

        assertTrue(applicationProperties.contains("spring.jpa.hibernate.ddl-auto=validate"));
        assertTrue(applicationProperties.contains("spring.flyway.validate-on-migrate=true"));
        assertTrue(applicationProperties.contains("spring.flyway.baseline-on-migrate=${SPRING_FLYWAY_BASELINE_ON_MIGRATE:true}"));
        assertTrue(applicationProperties.contains("spring.flyway.baseline-version=1"));
    }
}
