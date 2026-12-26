package com.smartcity.repository;

import com.smartcity.entity.ChatMessage;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

public interface ChatMessageRepository extends JpaRepository<ChatMessage, Long> {

    List<ChatMessage> findTop20ByUserIdOrderByCreatedAtDescIdDesc(Long userId);

    @Modifying
    @Transactional
    void deleteByUserId(Long userId);
}
