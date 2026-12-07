package com.sd.servico_agendamento.model;

import jakarta.persistence.*;
import lombok.*;

import java.time.LocalDateTime;

@Entity
@Table(name = "horarios", uniqueConstraints = @UniqueConstraint(columnNames = {"veterinario_id", "data_hora"}))
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class Horario {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "veterinario_id", nullable = false)
    private Long veterinarioId;

    @Column(name = "servico", nullable = false)
    private String servico;

    @Column(name = "data_hora", nullable = false)
    private LocalDateTime dataHora;

    @Builder.Default
    @Column(name = "disponivel", nullable = false)
    private boolean disponivel = true;

}
