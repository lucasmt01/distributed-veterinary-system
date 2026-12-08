package com.sd.servico_agendamento.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * Pedido de pagamento. Leva junto o contexto da consulta (tutor, animal, veterinário,
 * data) para o serviço de pagamentos não precisar ler as tabelas do agendamento.
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class PagamentoRequestDTO {
    @JsonProperty("agendamento_id")
    private Long agendamentoId;

    private Double total;

    @JsonProperty("payment_method")
    private String paymentMethod;

    @JsonProperty("customer_email")
    private String customerEmail;

    @JsonProperty("tutor_id")
    private Long tutorId;

    @JsonProperty("tutor_nome")
    private String tutorNome;

    @JsonProperty("animal_nome")
    private String animalNome;

    @JsonProperty("veterinario_nome")
    private String veterinarioNome;

    private String servico;

    @JsonProperty("data_hora")
    private String dataHora;
}
