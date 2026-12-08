package com.sd.servico_agendamento.model;

import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.UpdateTimestamp;

import java.time.LocalDateTime;

@Entity
@Table(name = "consultas")
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class Consulta {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "tutor_id", nullable = false)
    private Long tutorId;

    @Column(name = "animal_id", nullable = false)
    private Long animalId;

    @Column(name = "tutor_email")
    private String tutorEmail;

    @Column(name = "veterinario_id", nullable = false)
    private Long veterinarioId;

    @Column(nullable = false)
    private String servico;

    @ManyToOne
    @JoinColumn(name = "horario_id", nullable = false)
    private Horario horario;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private StatusConsulta status;

    // Cópia (snapshot) dos dados de outros serviços no momento do agendamento.
    // Assim as notificações não precisam ler tabelas de usuários/animais.
    @Column(name = "tutor_nome")
    private String tutorNome;

    @Column(name = "animal_nome")
    private String animalNome;

    @Column(name = "veterinario_nome")
    private String veterinarioNome;

    // Visão local do pagamento, atualizada pelas respostas/chamadas do serviço de pagamentos.
    @Column(name = "pagamento_id")
    private Long pagamentoId;

    @Column(name = "pagamento_status")
    private String pagamentoStatus;

    @CreationTimestamp
    @Column(name = "created_at", updatable = false)
    private LocalDateTime createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at")
    private LocalDateTime updatedAt;
}
