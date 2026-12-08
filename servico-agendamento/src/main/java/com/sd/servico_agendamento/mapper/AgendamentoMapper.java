package com.sd.servico_agendamento.mapper;
import com.sd.servico_agendamento.model.Consulta;
import com.sd.servico_agendamento.grpc.stubs.ConsultaResponse;
import java.util.*;
import org.springframework.stereotype.Component;
import lombok.RequiredArgsConstructor;

@Component @RequiredArgsConstructor
public class AgendamentoMapper {
    public ConsultaResponse toGrpcResponse(Consulta c) {
        var b = ConsultaResponse.newBuilder().setId(c.getId()).setTutorId(c.getTutorId()).setAnimalId(c.getAnimalId())
            .setVeterinarioId(c.getVeterinarioId()).setServico(c.getServico())
            .setDataHora(c.getHorario().getDataHora().toString()).setStatus(c.getStatus().name());
        // Visão local do pagamento (antes lia a tabela "payloads" do serviço de pagamentos)
        if (c.getPagamentoId() != null) b.setPagamentoId(c.getPagamentoId());
        if (c.getPagamentoStatus() != null) b.setPagamentoStatus(c.getPagamentoStatus());
        return b.build();
    }
    public Map<String,Object> toDTO(ConsultaResponse c) {
        Map<String,Object> map=new LinkedHashMap<>();
        map.put("id",c.getId()); map.put("tutorId",c.getTutorId()); map.put("animalId",c.getAnimalId());
        map.put("veterinarioId",c.getVeterinarioId()); map.put("servico",c.getServico()); map.put("dataHora",c.getDataHora());
        map.put("status",c.getStatus()); map.put("pagamentoId",c.getPagamentoId()); map.put("pagamentoStatus",c.getPagamentoStatus());
        return map;
    }
    public com.sd.servico_agendamento.grpc.stubs.Horario toGrpcHorario(com.sd.servico_agendamento.model.Horario h) {
        return com.sd.servico_agendamento.grpc.stubs.Horario.newBuilder().setId(h.getId()).setVeterinarioId(h.getVeterinarioId())
            .setDataHora(h.getDataHora().toString()).setDisponivel(h.isDisponivel()).build();
    }
}
