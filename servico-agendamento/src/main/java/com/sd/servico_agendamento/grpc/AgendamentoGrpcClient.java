package com.sd.servico_agendamento.grpc;
import com.sd.servico_agendamento.grpc.stubs.*;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import java.util.concurrent.TimeUnit;
@Component @RequiredArgsConstructor
public class AgendamentoGrpcClient {
    private final AgendamentoServiceGrpc.AgendamentoServiceBlockingStub stub;
    public AgendamentoServiceGrpc.AgendamentoServiceBlockingStub call() { return stub.withDeadlineAfter(15,TimeUnit.SECONDS); }
}
