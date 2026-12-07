package com.sd.servico_agendamento.dto;

import lombok.Builder;
import lombok.Data;

@Data
@Builder
public class ConsultaDTO {
    private Long id;
    private Long tutorId;
    private Long veterinarioId;
    private String servico;
    private String dataHora;
    private String status;
    private String mensagem;
}
