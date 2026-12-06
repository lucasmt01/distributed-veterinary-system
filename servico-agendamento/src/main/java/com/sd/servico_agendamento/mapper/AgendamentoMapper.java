package com.sd.servico_agendamento.mapper;
import com.sd.servico_agendamento.model.Consulta;
import com.sd.servico_agendamento.grpc.stubs.ConsultaResponse;
import java.util.*;
import org.springframework.stereotype.Component;
import org.springframework.jdbc.core.JdbcTemplate;
import lombok.RequiredArgsConstructor;

@Component @RequiredArgsConstructor
public class AgendamentoMapper {
    private final JdbcTemplate db;
    public ConsultaResponse toGrpcResponse(Consulta c) {
        var b=ConsultaResponse.newBuilder().setId(c.getId()).setTutorId(c.getTutorId()).setAnimalId(c.getAnimalId())
            .setVeterinarioId(c.getVeterinarioId()).setServico(c.getServico()).setDataHora(c.getHorario().getDataHora().toString()).setStatus(c.getStatus().name());
        var payments=db.queryForList("SELECT id,status FROM payloads WHERE agendamento_id=?",c.getId());
        if(!payments.isEmpty()) b.setPagamentoId(((Number)payments.get(0).get("id")).longValue()).setPagamentoStatus((String)payments.get(0).get("status"));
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
