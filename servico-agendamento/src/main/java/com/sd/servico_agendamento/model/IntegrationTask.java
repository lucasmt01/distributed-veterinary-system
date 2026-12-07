package com.sd.servico_agendamento.model;

import jakarta.persistence.*;
import lombok.*;

@Entity
@Table(name="integration_tasks")
@Getter @Setter @NoArgsConstructor
public class IntegrationTask {
    @Id @GeneratedValue(strategy=GenerationType.IDENTITY) private Long id;
    @Column(nullable=false) private Long consultaId;
    @Column(nullable=false) private String action;
    private boolean processed;
    private int attempts;
    public IntegrationTask(Long consultaId, String action) { this.consultaId=consultaId; this.action=action; }
}
