package com.sd.servico_agendamento.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.Getter;
import lombok.NoArgsConstructor;

/**
 * Uma linha por veterinário, só para serializar reservas/publicações da agenda dele
 * (SELECT ... FOR UPDATE nesta linha). Antes o lock era feito na tabela app_users,
 * que pertence ao serviço de usuários.
 */
@Entity
@Table(name = "veterinario_agenda")
@Getter
@NoArgsConstructor
public class VeterinarioAgenda {
    @Id
    @Column(name = "veterinario_id")
    private Long veterinarioId;
}
