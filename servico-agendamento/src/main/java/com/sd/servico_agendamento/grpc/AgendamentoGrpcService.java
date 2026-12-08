package com.sd.servico_agendamento.grpc;
import com.sd.servico_agendamento.grpc.stubs.*;
import com.sd.servico_agendamento.config.RequestId;
import com.sd.servico_agendamento.mapper.AgendamentoMapper;
import com.sd.servico_agendamento.service.*;
import io.grpc.stub.StreamObserver;
import io.grpc.Status;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.function.Supplier;

@Service @RequiredArgsConstructor
public class AgendamentoGrpcService extends AgendamentoServiceGrpc.AgendamentoServiceImplBase {
    private final AgendamentoService service;
    private final AgendamentoMapper mapper;
    private final UserAuth auth;
    private final ObjectMapper json;
    private static final org.slf4j.Logger log = org.slf4j.LoggerFactory.getLogger(AgendamentoGrpcService.class);

    private <T> void execute(StreamObserver<T> observer,Supplier<T> action) {
        // Correlation-id vindo do gateway (metadata gRPC) → MDC para os logs desta chamada
        RequestId.set(RequestId.CONTEXT_KEY.get());
        try {
            observer.onNext(action.get());
            observer.onCompleted();
        } catch (io.grpc.StatusRuntimeException e) {
            log.info("gRPC recusado: {} {}", e.getStatus().getCode(), e.getStatus().getDescription());
            observer.onError(e);
        } catch (Exception e) {
            log.error("Falha gRPC", e);
            observer.onError(Status.INTERNAL.withDescription("Falha no serviço de agendamento").asRuntimeException());
        } finally {
            RequestId.set(null);
        }
    }
    @Override public void agendarConsulta(AgendarConsultaRequest r,StreamObserver<ConsultaResponse> o) {
        execute(o,()->mapper.toGrpcResponse(service.agendar(auth.require(r.getToken()),r.getTutorId(),r.getAnimalId(),r.getVeterinarioId(),r.getServico(),r.getDataHora())));
    }
    @Override public void consultarStatus(ConsultarStatusRequest r,StreamObserver<ConsultaResponse> o) {
        execute(o,()->mapper.toGrpcResponse(service.buscar(auth.require(r.getToken()),r.getConsultaId())));
    }
    @Override public void cancelarConsulta(CancelarConsultaRequest r,StreamObserver<ConsultaResponse> o) {
        execute(o,()->mapper.toGrpcResponse(service.cancelar(auth.require(r.getToken()),r.getConsultaId())));
    }
    @Override public void atualizarStatusConsulta(AtualizarStatusRequest r,StreamObserver<ConsultaResponse> o) {
        execute(o,()->{auth.internal(r.getServiceToken()); return mapper.toGrpcResponse(service.confirmar(r.getConsultaId(),r.getNovoStatus()));});
    }
    @Override public void listarHorariosDisponiveis(ListarHorariosRequest r,StreamObserver<ListarHorariosResponse> o) {
        execute(o,()->{ auth.require(r.getToken()); return ListarHorariosResponse.newBuilder().addAllDisponiveis(
            service.disponiveis(r.getVeterinarioId(),r.getServico()).stream().map(mapper::toGrpcHorario).toList()).build(); });
    }
    @Override public void listarConsultas(ListarConsultasRequest r,StreamObserver<ListarConsultasResponse> o) {
        execute(o,()->ListarConsultasResponse.newBuilder().addAllConsultas(service.listar(auth.require(r.getToken())).stream().map(mapper::toGrpcResponse).toList()).build());
    }
    @Override public void publicarHorario(PublicarHorarioRequest r,StreamObserver<Horario> o) {
        execute(o,()->mapper.toGrpcHorario(service.publicar(auth.require(r.getToken()),r.getVeterinarioId(),r.getServico(),r.getDataHora())));
    }
    @Override public void listarCatalogo(ListarConsultasRequest r,StreamObserver<CatalogoResponse> o) {
        execute(o,()->{auth.require(r.getToken()); try {return CatalogoResponse.newBuilder().setJson(json.writeValueAsString(service.catalogo())).build();}
            catch(Exception e){throw Status.INTERNAL.asRuntimeException();}});
    }
}
