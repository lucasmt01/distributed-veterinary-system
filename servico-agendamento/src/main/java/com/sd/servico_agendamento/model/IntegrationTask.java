package com.sd.servico_agendamento.model;

import jakarta.persistence.*;
import lombok.*;

import java.time.LocalDateTime;

/**
 * Outbox transacional: gravada junto com a mudança da consulta e processada depois
 * pelo IntegrationWorker (pagamentos + notificação).
 */
@Entity
@Table(name = "integration_tasks", indexes = {
        @Index(name = "idx_task_status", columnList = "status,next_attempt_at"),
        @Index(name = "idx_task_consulta", columnList = "consulta_id,status")})
@Getter @Setter @NoArgsConstructor
public class IntegrationTask {
    public enum State { PENDING, PROCESSING, DONE, FAILED }

    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "consulta_id", nullable = false)
    private Long consultaId;

    @Column(nullable = false, length = 20)
    private String action;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private State status = State.PENDING;

    @Column(nullable = false)
    private int attempts;

    /** Backoff: só é reprocessada a partir deste instante (null = imediatamente). */
    @Column(name = "next_attempt_at")
    private LocalDateTime nextAttemptAt;

    /** Lease: até quando a réplica que reservou a tarefa tem exclusividade. */
    @Column(name = "locked_until")
    private LocalDateTime lockedUntil;

    @Column(name = "locked_by", length = 80)
    private String lockedBy;

    @Column(name = "last_error", length = 300)
    private String lastError;

    @Column(name = "request_id", length = 64)
    private String requestId;

    public IntegrationTask(Long consultaId, String action, String requestId) {
        this.consultaId = consultaId;
        this.action = action;
        this.requestId = requestId;
    }
}
