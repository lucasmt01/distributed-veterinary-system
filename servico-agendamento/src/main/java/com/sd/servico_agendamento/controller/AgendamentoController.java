package com.sd.servico_agendamento.controller;
import com.sd.servico_agendamento.grpc.AgendamentoGrpcClient;
import com.sd.servico_agendamento.grpc.stubs.*;
import com.sd.servico_agendamento.mapper.AgendamentoMapper;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
import lombok.RequiredArgsConstructor;
import java.util.*;
import com.fasterxml.jackson.databind.ObjectMapper;

@RestController @RequestMapping("/api") @RequiredArgsConstructor
public class AgendamentoController {
    private final AgendamentoGrpcClient grpc;
    private final AgendamentoMapper mapper;
    private final ObjectMapper json;
    private String token(String header) {return header.startsWith("Bearer ")?header.substring(7):"";}
    @PostMapping("/agendamentos") public ResponseEntity<?> agendar(@RequestHeader(value="Authorization",defaultValue="") String h,@RequestBody ConsultaRequest r) {
        var result=grpc.call().agendarConsulta(AgendarConsultaRequest.newBuilder().setToken(token(h)).setTutorId(r.tutorId())
            .setAnimalId(r.animalId()).setVeterinarioId(r.veterinarioId()).setServico(Objects.toString(r.servico(),""))
            .setDataHora(Objects.toString(r.dataHora(),"")).build());
        return ResponseEntity.status(201).body(mapper.toDTO(result));
    }
    @GetMapping("/agendamentos") public Object listar(@RequestHeader(value="Authorization",defaultValue="") String h) {
        return grpc.call().listarConsultas(ListarConsultasRequest.newBuilder().setToken(token(h)).build()).getConsultasList().stream().map(mapper::toDTO).toList();
    }
    @GetMapping("/agendamentos/{id}") public Object consultar(@PathVariable long id,@RequestHeader(value="Authorization",defaultValue="") String h) {
        return mapper.toDTO(grpc.call().consultarStatus(ConsultarStatusRequest.newBuilder().setConsultaId(id).setToken(token(h)).build()));
    }
    @DeleteMapping("/agendamentos/{id}") public Object cancelar(@PathVariable long id,@RequestHeader(value="Authorization",defaultValue="") String h) {
        return mapper.toDTO(grpc.call().cancelarConsulta(CancelarConsultaRequest.newBuilder().setConsultaId(id).setToken(token(h)).build()));
    }
    @PutMapping("/agendamentos/{id}/status") public Object status(@PathVariable long id,@RequestParam String status,@RequestHeader(value="X-Service-Token",defaultValue="") String key) {
        return mapper.toDTO(grpc.call().atualizarStatusConsulta(AtualizarStatusRequest.newBuilder().setConsultaId(id).setNovoStatus(status).setServiceToken(key).build()));
    }
    @GetMapping("/agendamentos/horarios") public Object horarios(@RequestParam long veterinarioId,@RequestParam String servico,@RequestHeader(value="Authorization",defaultValue="") String h) {
        return grpc.call().listarHorariosDisponiveis(ListarHorariosRequest.newBuilder().setVeterinarioId(veterinarioId).setServico(servico).setToken(token(h)).build())
            .getDisponiveisList().stream().map(x->Map.of("id",x.getId(),"veterinarioId",x.getVeterinarioId(),"dataHora",x.getDataHora(),"disponivel",x.getDisponivel())).toList();
    }
    @GetMapping({"/veterinarios","/servicos"}) public Object catalogo(@RequestHeader(value="Authorization",defaultValue="") String h) throws Exception {
        return json.readValue(grpc.call().listarCatalogo(ListarConsultasRequest.newBuilder().setToken(token(h)).build()).getJson(),Map.class);
    }
    @ExceptionHandler(io.grpc.StatusRuntimeException.class) public ResponseEntity<?> error(io.grpc.StatusRuntimeException e) {
        int status=switch(e.getStatus().getCode()) {case UNAUTHENTICATED->401;case PERMISSION_DENIED->403;case NOT_FOUND->404;
            case INVALID_ARGUMENT->400;case ALREADY_EXISTS,FAILED_PRECONDITION,ABORTED->409;case UNAVAILABLE,DEADLINE_EXCEEDED->503;default->500;};
        return ResponseEntity.status(status).body(Map.of("message",Objects.toString(e.getStatus().getDescription(),"Falha de comunicação")));
    }
    public record ConsultaRequest(long tutorId,long animalId,long veterinarioId,String servico,String dataHora) {}
}
